// TraceWriter.cpp - HM trace writer implementation
//
// Emits normalized trace data as raw msgpack (no zstd dependency).
// The Python trace_reader.py auto-detects raw vs zstd-compressed data.

#include "TraceWriter.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <ctime>
#include <vector>

namespace trace {

static const char MAGIC[] = "HMTRACE";
static const int TRACE_VERSION = 1;

// Minimal msgpack encoder (standalone class, not nested)
class MsgpackBuffer {
public:
    void write_bytes(const void* data, size_t len) {
        const uint8_t* p = static_cast<const uint8_t*>(data);
        m_data.insert(m_data.end(), p, p + len);
    }
    void write_u8(uint8_t v) { m_data.push_back(v); }
    void write_u16(uint16_t v) {
        m_data.push_back(0xCD);
        m_data.push_back((v >> 8) & 0xFF);
        m_data.push_back(v & 0xFF);
    }
    void write_u32(uint32_t v) {
        m_data.push_back(0xCE);
        for (int i = 3; i >= 0; i--)
            m_data.push_back((v >> (i * 8)) & 0xFF);
    }
    void write_i32(int32_t v) {
        m_data.push_back(0xD2);
        uint32_t u = static_cast<uint32_t>(v);
        for (int i = 3; i >= 0; i--)
            m_data.push_back((u >> (i * 8)) & 0xFF);
    }
    void write_i16(int16_t v) {
        m_data.push_back(0xD1);
        uint16_t u = static_cast<uint16_t>(v);
        m_data.push_back((u >> 8) & 0xFF);
        m_data.push_back(u & 0xFF);
    }
    void write_str(const std::string& s) {
        if (s.size() < 32) {
            m_data.push_back(0xA0 | static_cast<uint8_t>(s.size()));
        } else if (s.size() <= 0xFF) {
            m_data.push_back(0xD9);
            m_data.push_back(static_cast<uint8_t>(s.size()));
        } else {
            m_data.push_back(0xDA);
            m_data.push_back((s.size() >> 8) & 0xFF);
            m_data.push_back(s.size() & 0xFF);
        }
        m_data.insert(m_data.end(), s.begin(), s.end());
    }
    void write_bool(bool b) {
        m_data.push_back(b ? 0xC3 : 0xC2);
    }
    void write_f64(double v) {
        m_data.push_back(0xCB);
        uint64_t u;
        std::memcpy(&u, &v, sizeof(u));
        for (int i = 7; i >= 0; i--)
            m_data.push_back((u >> (i * 8)) & 0xFF);
    }
    void write_nil() { m_data.push_back(0xC0); }

    void write_map_header(size_t n) {
        if (n < 16) {
            m_data.push_back(0x80 | static_cast<uint8_t>(n));
        } else {
            m_data.push_back(0xDE);
            m_data.push_back((n >> 8) & 0xFF);
            m_data.push_back(n & 0xFF);
        }
    }
    void write_array_header(size_t n) {
        if (n < 16) {
            m_data.push_back(0x90 | static_cast<uint8_t>(n));
        } else {
            m_data.push_back(0xDC);
            m_data.push_back((n >> 8) & 0xFF);
            m_data.push_back(n & 0xFF);
        }
    }

    void write_bin(const std::vector<int32_t>& arr) {
        if (arr.empty()) {
            write_nil();
            return;
        }
        size_t nbytes = arr.size() * sizeof(int32_t);
        if (nbytes <= 0xFF) {
            m_data.push_back(0xC4);
            m_data.push_back(static_cast<uint8_t>(nbytes));
        } else if (nbytes <= 0xFFFF) {
            m_data.push_back(0xC5);
            m_data.push_back((nbytes >> 8) & 0xFF);
            m_data.push_back(nbytes & 0xFF);
        } else {
            m_data.push_back(0xC6);
            for (int i = 3; i >= 0; i--)
                m_data.push_back((nbytes >> (i * 8)) & 0xFF);
        }
        const uint8_t* p = reinterpret_cast<const uint8_t*>(arr.data());
        m_data.insert(m_data.end(), p, p + nbytes);
    }

    void write_bin_raw(const void* data, size_t nbytes) {
        if (nbytes == 0) {
            write_nil();
            return;
        }
        if (nbytes <= 0xFF) {
            m_data.push_back(0xC4);
            m_data.push_back(static_cast<uint8_t>(nbytes));
        } else if (nbytes <= 0xFFFF) {
            m_data.push_back(0xC5);
            m_data.push_back((nbytes >> 8) & 0xFF);
            m_data.push_back(nbytes & 0xFF);
        } else {
            m_data.push_back(0xC6);
            for (int i = 3; i >= 0; i--)
                m_data.push_back((nbytes >> (i * 8)) & 0xFF);
        }
        const uint8_t* p = static_cast<const uint8_t*>(data);
        m_data.insert(m_data.end(), p, p + nbytes);
    }

    const std::vector<uint8_t>& data() const { return m_data; }
    void clear() { m_data.clear(); }

private:
    std::vector<uint8_t> m_data;
};

// Encode array as {dtype, shape, bytes} dict (matching Python _encode_array)
static void encode_array(MsgpackBuffer& buf, const std::vector<int32_t>& arr,
                         const std::vector<int>& shape) {
    buf.write_map_header(3);
    buf.write_str("dtype");
    buf.write_str("int32");
    buf.write_str("shape");
    buf.write_array_header(shape.size());
    for (int s : shape)
        buf.write_i32(s);
    buf.write_str("bytes");
    buf.write_bin(arr);
}

// Encode int16 array (for sample data: reconstruction, original)
static void encode_array_i16(MsgpackBuffer& buf, const std::vector<int16_t>& arr,
                             const std::vector<int>& shape) {
    buf.write_map_header(3);
    buf.write_str("dtype");
    buf.write_str("int16");
    buf.write_str("shape");
    buf.write_array_header(shape.size());
    for (int s : shape)
        buf.write_i32(s);
    buf.write_str("bytes");
    buf.write_bin_raw(arr.data(), arr.size() * sizeof(int16_t));
}

static void encode_mv(MsgpackBuffer& buf, const MVData& mv) {
    buf.write_map_header(2);
    buf.write_str("x_qpel");
    buf.write_i32(mv.x_qpel);
    buf.write_str("y_qpel");
    buf.write_i32(mv.y_qpel);
}

// Chroma shape for a TU with luma dimensions (lumaH, lumaW). Normally the
// chroma region is half the luma TU, but a 4x4 luma TU steps the chroma TU
// up to the parent CU size, so the chroma data can exceed
// (height>>1)*(width>>1). Infer the shape from the actual data size in that
// case (chroma blocks are square).
static std::vector<int> chroma_shape(const std::vector<int16_t>& data, int lumaH, int lumaW) {
    int stdH = lumaH >> 1;
    int stdW = lumaW >> 1;
    int dataSize = (int)data.size();
    if (dataSize > 0 && dataSize != stdH * stdW) {
        int side = (int)std::sqrt((double)dataSize);
        return {side, side};
    }
    return {stdH, stdW};
}

static std::vector<int> chroma_shape_i32(const std::vector<int32_t>& data, int lumaH, int lumaW) {
    int stdH = lumaH >> 1;
    int stdW = lumaW >> 1;
    int dataSize = (int)data.size();
    if (dataSize > 0 && dataSize != stdH * stdW) {
        int side = (int)std::sqrt((double)dataSize);
        return {side, side};
    }
    return {stdH, stdW};
}

static void encode_pu(MsgpackBuffer& buf, const PUData& pu) {
    buf.write_map_header(15);
    buf.write_str("x");                   buf.write_i32(pu.x);
    buf.write_str("y");                   buf.write_i32(pu.y);
    buf.write_str("width");               buf.write_i32(pu.width);
    buf.write_str("height");              buf.write_i32(pu.height);
    buf.write_str("pred_mode");           buf.write_str(pu.pred_mode);
    buf.write_str("inter_dir");           buf.write_i32(pu.inter_dir);
    buf.write_str("ref_idx_l0");          buf.write_i32(pu.ref_idx_l0);
    buf.write_str("ref_idx_l1");          buf.write_i32(pu.ref_idx_l1);
    buf.write_str("mv_l0");
    if (pu.has_mv_l0) { encode_mv(buf, pu.mv_l0); }
    else { buf.write_nil(); }
    buf.write_str("mv_l1");
    if (pu.has_mv_l1) { encode_mv(buf, pu.mv_l1); }
    else { buf.write_nil(); }
    buf.write_str("intra_luma_mode");     buf.write_i32(pu.intra_luma_mode);
    buf.write_str("intra_chroma_mode");   buf.write_i32(pu.intra_chroma_mode);
    buf.write_str("prediction_l0");
    if (pu.prediction_l0.empty()) { buf.write_nil(); }
    else { encode_array_i16(buf, pu.prediction_l0, {(int)pu.height, (int)pu.width}); }
    buf.write_str("prediction_l1");
    if (pu.prediction_l1.empty()) { buf.write_nil(); }
    else { encode_array_i16(buf, pu.prediction_l1, {(int)pu.height, (int)pu.width}); }
    buf.write_str("prediction_final");
    if (pu.prediction_final.empty()) { buf.write_nil(); }
    else { encode_array_i16(buf, pu.prediction_final, {(int)pu.height, (int)pu.width}); }
}

static void encode_tu(MsgpackBuffer& buf, const TUData& tu) {
    buf.write_map_header(22);
    buf.write_str("x");           buf.write_i32(tu.x);
    buf.write_str("y");           buf.write_i32(tu.y);
    buf.write_str("width");       buf.write_i32(tu.width);
    buf.write_str("height");      buf.write_i32(tu.height);
    buf.write_str("cbf_y");       buf.write_i32(tu.cbf_y);
    buf.write_str("cbf_cb");      buf.write_i32(tu.cbf_cb);
    buf.write_str("cbf_cr");      buf.write_i32(tu.cbf_cr);
    buf.write_str("coeff_y");     encode_array(buf, tu.coeff_y, {(int)tu.height, (int)tu.width});
    buf.write_str("coeff_cb");    encode_array(buf, tu.coeff_cb, chroma_shape_i32(tu.coeff_cb, tu.height, tu.width));
    buf.write_str("coeff_cr");    encode_array(buf, tu.coeff_cr, chroma_shape_i32(tu.coeff_cr, tu.height, tu.width));
    buf.write_str("recon_y");     encode_array_i16(buf, tu.recon_y, {(int)tu.height, (int)tu.width});
    buf.write_str("recon_cb");    encode_array_i16(buf, tu.recon_cb, chroma_shape(tu.recon_cb, tu.height, tu.width));
    buf.write_str("recon_cr");    encode_array_i16(buf, tu.recon_cr, chroma_shape(tu.recon_cr, tu.height, tu.width));
    buf.write_str("inverse_quant_y");   encode_array_i16(buf, tu.inverse_quant_y, {(int)tu.height, (int)tu.width});
    buf.write_str("inverse_quant_cb");  encode_array_i16(buf, tu.inverse_quant_cb, chroma_shape(tu.inverse_quant_cb, tu.height, tu.width));
    buf.write_str("inverse_quant_cr");  encode_array_i16(buf, tu.inverse_quant_cr, chroma_shape(tu.inverse_quant_cr, tu.height, tu.width));
    buf.write_str("residual_y");   encode_array_i16(buf, tu.residual_y, {(int)tu.height, (int)tu.width});
    buf.write_str("residual_cb");  encode_array_i16(buf, tu.residual_cb, chroma_shape(tu.residual_cb, tu.height, tu.width));
    buf.write_str("residual_cr");  encode_array_i16(buf, tu.residual_cr, chroma_shape(tu.residual_cr, tu.height, tu.width));
    buf.write_str("prediction_y"); encode_array_i16(buf, tu.prediction_y, {(int)tu.height, (int)tu.width});
    buf.write_str("prediction_cb"); encode_array_i16(buf, tu.prediction_cb, chroma_shape(tu.prediction_cb, tu.height, tu.width));
    buf.write_str("prediction_cr"); encode_array_i16(buf, tu.prediction_cr, chroma_shape(tu.prediction_cr, tu.height, tu.width));
}

// Encode ModeCandidate as a msgpack map
static void encode_mode_candidate(MsgpackBuffer& buf, const ModeCandidate& mc) {
    buf.write_map_header(14);
    buf.write_str("candidate_type");    buf.write_str(mc.candidate_type);
    buf.write_str("partition_mode");    buf.write_str(mc.partition_mode);
    buf.write_str("intra_mode");        buf.write_i32(mc.intra_mode);
    buf.write_str("ref_idx");           buf.write_i32(mc.ref_idx);
    buf.write_str("mv");
    if (mc.mv) {
        encode_mv(buf, *mc.mv);
    } else {
        buf.write_nil();
    }
    buf.write_str("mvp_idx");           buf.write_i32(mc.mvp_idx);
    buf.write_str("bits");              buf.write_i32(mc.bits);
    buf.write_str("distortion");        buf.write_i32(mc.distortion);
    buf.write_str("sad");               buf.write_i32(mc.sad);
    buf.write_str("satd");              buf.write_i32(mc.satd);
    buf.write_str("lambda");            buf.write_f64(mc.rd_lambda);
    buf.write_str("rd_cost");           buf.write_f64(mc.rd_cost);
    buf.write_str("candidate_rank");    buf.write_i32(mc.candidate_rank);
    buf.write_str("selected_flag");     buf.write_bool(mc.selected_flag);
}

// Encode IntraCandidate as a msgpack map
static void encode_intra_candidate(MsgpackBuffer& buf, const IntraCandidate& ic) {
    buf.write_map_header(9);
    buf.write_str("intra_mode");        buf.write_i32(ic.intra_mode);
    buf.write_str("sad");               buf.write_i32(ic.sad);
    buf.write_str("satd");              buf.write_i32(ic.satd);
    buf.write_str("bits");              buf.write_i32(ic.bits);
    buf.write_str("lambda");            buf.write_f64(ic.rd_lambda);
    buf.write_str("rd_cost");           buf.write_f64(ic.rd_cost);
    buf.write_str("candidate_rank");    buf.write_i32(ic.candidate_rank);
    buf.write_str("selected_flag");     buf.write_bool(ic.selected_flag);
    // Prediction block: infer square side from data size so the Python reader
    // reconstructs the luma block shape. Empty prediction serializes as nil.
    buf.write_str("prediction");
    if (ic.prediction.empty()) { buf.write_nil(); }
    else {
        int side = (int)std::sqrt((double)ic.prediction.size());
        encode_array_i16(buf, ic.prediction, {side, side});
    }
}

// Encode MvpCandidate as a msgpack map
static void encode_mvp_candidate(MsgpackBuffer& buf, const MvpCandidate& mc) {
    buf.write_map_header(7);
    buf.write_str("ref_list");        buf.write_i32(mc.ref_list);
    buf.write_str("ref_idx");         buf.write_i32(mc.ref_idx);
    buf.write_str("mvp_idx");         buf.write_i32(mc.mvp_idx);
    buf.write_str("mv");              encode_mv(buf, mc.mv);
    buf.write_str("template_cost");   buf.write_i32(mc.template_cost);
    buf.write_str("candidate_rank");  buf.write_i32(mc.candidate_rank);
    buf.write_str("selected_flag");   buf.write_bool(mc.selected_flag);
}

// Encode MotionCandidate as a msgpack map
static void encode_motion_candidate(MsgpackBuffer& buf, const MotionCandidate& mc) {
    buf.write_map_header(7);
    buf.write_str("ref_list");        buf.write_i32(mc.ref_list);
    buf.write_str("ref_idx");         buf.write_i32(mc.ref_idx);
    buf.write_str("mv");              encode_mv(buf, mc.mv);
    buf.write_str("cost");            buf.write_i32(mc.cost);
    buf.write_str("stage");           buf.write_i32(mc.stage);
    buf.write_str("candidate_rank");  buf.write_i32(mc.candidate_rank);
    buf.write_str("selected_flag");   buf.write_bool(mc.selected_flag);
}

// Encode RdoqData as a msgpack map
static void encode_rdoq_data(MsgpackBuffer& buf, const RdoqData& r) {
    buf.write_map_header(8);
    buf.write_str("x");            buf.write_i32(r.x);
    buf.write_str("y");            buf.write_i32(r.y);
    buf.write_str("width");        buf.write_i32(r.width);
    buf.write_str("height");       buf.write_i32(r.height);
    buf.write_str("component");    buf.write_i32(r.component);
    buf.write_str("rdoq_applied"); buf.write_bool(r.rdoq_applied);
    buf.write_str("nnz");          buf.write_i32(r.nnz);
    buf.write_str("abs_sum");      buf.write_i32(r.abs_sum);
}

static void encode_cu(MsgpackBuffer& buf, const CUData& cu) {
    buf.write_map_header(20);
    buf.write_str("x");           buf.write_i32(cu.x);
    buf.write_str("y");           buf.write_i32(cu.y);
    buf.write_str("width");       buf.write_i32(cu.width);
    buf.write_str("height");      buf.write_i32(cu.height);
    buf.write_str("depth");       buf.write_i32(cu.depth);
    buf.write_str("qp");          buf.write_i32(cu.qp);
    buf.write_str("skip_flag");   buf.write_bool(cu.skip_flag);
    buf.write_str("merge_flag");  buf.write_bool(cu.merge_flag);
    buf.write_str("pred_mode");   buf.write_str(cu.pred_mode);
    buf.write_str("pus");
    buf.write_array_header(cu.pus.size());
    for (const auto& pu : cu.pus)
        encode_pu(buf, pu);
    buf.write_str("tus");
    buf.write_array_header(cu.tus.size());
    for (const auto& tu : cu.tus)
        encode_tu(buf, tu);
    buf.write_str("children");
    buf.write_array_header(cu.children.size());
    for (const auto& child : cu.children)
        encode_cu(buf, child);
    buf.write_str("mode_candidates");
    buf.write_array_header(cu.mode_candidates.size());
    for (size_t i = 0; i < cu.mode_candidates.size(); i++)
        encode_mode_candidate(buf, cu.mode_candidates[i]);
    buf.write_str("intra_candidates");
    buf.write_array_header(cu.intra_candidates.size());
    for (size_t i = 0; i < cu.intra_candidates.size(); i++)
        encode_intra_candidate(buf, cu.intra_candidates[i]);
    buf.write_str("mvp_candidates");
    buf.write_array_header(cu.mvp_candidates.size());
    for (size_t i = 0; i < cu.mvp_candidates.size(); i++)
        encode_mvp_candidate(buf, cu.mvp_candidates[i]);
    buf.write_str("motion_candidates");
    buf.write_array_header(cu.motion_candidates.size());
    for (size_t i = 0; i < cu.motion_candidates.size(); i++)
        encode_motion_candidate(buf, cu.motion_candidates[i]);
    buf.write_str("rdoq_data");
    buf.write_array_header(cu.rdoq_data.size());
    for (size_t i = 0; i < cu.rdoq_data.size(); i++)
        encode_rdoq_data(buf, cu.rdoq_data[i]);
    buf.write_str("original_y");   encode_array_i16(buf, cu.original_y, {(int)cu.height, (int)cu.width});
    buf.write_str("original_cb");  encode_array_i16(buf, cu.original_cb, {(int)(cu.height>>1), (int)(cu.width>>1)});
    buf.write_str("original_cr");  encode_array_i16(buf, cu.original_cr, {(int)(cu.height>>1), (int)(cu.width>>1)});
}

static void encode_ctu(MsgpackBuffer& buf, const CTUData& ctu) {
    buf.write_map_header(6);
    buf.write_str("address");  buf.write_i32(ctu.address);
    buf.write_str("x");        buf.write_i32(ctu.x);
    buf.write_str("y");        buf.write_i32(ctu.y);
    buf.write_str("width");    buf.write_i32(ctu.width);
    buf.write_str("height");   buf.write_i32(ctu.height);
    buf.write_str("cus");
    buf.write_array_header(ctu.cus.size());
    for (const auto& cu : ctu.cus)
        encode_cu(buf, cu);
}

static void encode_picture(MsgpackBuffer& buf, const PictureData& pic) {
    buf.write_map_header(10);
    buf.write_str("poc");           buf.write_i32(pic.poc);
    buf.write_str("temporal_id");   buf.write_i32(pic.temporal_id);
    buf.write_str("slice_type");    buf.write_str(pic.slice_type);
    buf.write_str("nal_type");      buf.write_str(pic.nal_type);
    buf.write_str("slice_index");   buf.write_i32(pic.slice_index);
    buf.write_str("width");         buf.write_i32(pic.width);
    buf.write_str("height");        buf.write_i32(pic.height);
    buf.write_str("bit_depth");     buf.write_i32(pic.bit_depth);
    buf.write_str("creation_date"); buf.write_str(pic.creation_date);
    buf.write_str("ctus");
    buf.write_array_header(pic.ctus.size());
    for (const auto& ctu : pic.ctus)
        encode_ctu(buf, ctu);
}

TraceWriter::TraceWriter() : m_open(false), m_headerWritten(false) {}

TraceWriter::~TraceWriter() {
    close();
}

bool TraceWriter::open(const std::string& path) {
    m_file.open(path, std::ios::binary);
    m_open = m_file.is_open();
    if (m_open) {
        m_file.write(MAGIC, sizeof(MAGIC) - 1);
    }
    return m_open;
}

void TraceWriter::setMetadata(const std::string& hmVersion, const std::string& mode,
                              const std::string& bitstreamHash) {
    m_header.hm_version = hmVersion;
    m_header.mode = mode;
    m_header.bitstream_hash = bitstreamHash;
}

void TraceWriter::close() {
    if (!m_open) return;

    // Write the index trailer: [raw msgpack index][4-byte length]
    MsgpackBuffer idx_buf;
    idx_buf.write_map_header(1);
    idx_buf.write_str("picture_offsets");
    idx_buf.write_array_header(m_pictureOffsets.size());
    for (uint32_t off : m_pictureOffsets)
        idx_buf.write_u32(off);

    const auto& idx_data = idx_buf.data();
    m_file.write(reinterpret_cast<const char*>(idx_data.data()), idx_data.size());

    uint32_t idx_len = static_cast<uint32_t>(idx_data.size());
    for (int i = 3; i >= 0; i--)
        m_file.put((idx_len >> (i * 8)) & 0xFF);

    m_file.flush();
    m_file.close();
    m_open = false;
}

void TraceWriter::writeHeader(const Header& header) {
    // Preserve metadata set via setMetadata (bitstream hash, mode).
    std::string prevHash = m_header.bitstream_hash;
    std::string prevMode = m_header.mode;
    std::string prevVersion = m_header.hm_version;
    m_header = header;
    if (!prevHash.empty()) m_header.bitstream_hash = prevHash;
    if (!prevMode.empty()) m_header.mode = prevMode;
    if (!prevVersion.empty()) m_header.hm_version = prevVersion;

    if (!m_open) return;
    // Header is flushed lazily on the first writePicture() so the decoder can
    // fill in SPS dimensions after parsing. If the caller already knows all
    // fields, flush immediately so the file remains parseable even if no
    // picture is ever written.
    flushHeaderIfNeeded();
}

void TraceWriter::flushHeaderIfNeeded() {
    if (m_headerWritten || !m_open) return;

    MsgpackBuffer buf;
    buf.write_map_header(10);
    buf.write_str("magic");            buf.write_str(MAGIC);
    buf.write_str("version");          buf.write_u32(TRACE_VERSION);
    buf.write_str("hm_version");       buf.write_str(m_header.hm_version);
    buf.write_str("mode");             buf.write_str(m_header.mode);
    buf.write_str("bitstream_hash");   buf.write_str(m_header.bitstream_hash);
    buf.write_str("width");            buf.write_u32(m_header.width);
    buf.write_str("height");           buf.write_u32(m_header.height);
    buf.write_str("bit_depth");        buf.write_u32(m_header.bit_depth);
    buf.write_str("chroma_format");    buf.write_u32(m_header.chroma_format);
    buf.write_str("creation_date");    buf.write_str(m_header.creation_date);

    writeBlock(buf.data());
    m_headerWritten = true;
}

void TraceWriter::writePicture(const PictureData& pic) {
    // Flush the header first so the SPS-based width/height are correct.
    flushHeaderIfNeeded();

    m_pictureOffsets.push_back(static_cast<uint32_t>(m_file.tellp()));

    MsgpackBuffer buf;
    encode_picture(buf, pic);
    writeBlock(buf.data());
}

void TraceWriter::writeRaw(const void* data, size_t size) {
    if (m_open)
        m_file.write(static_cast<const char*>(data), size);
}

void TraceWriter::writeBlock(const std::vector<uint8_t>& data) {
    // Write: [4-byte big-endian length][raw msgpack data]
    uint32_t len = static_cast<uint32_t>(data.size());
    for (int i = 3; i >= 0; i--)
        m_file.put((len >> (i * 8)) & 0xFF);
    m_file.write(reinterpret_cast<const char*>(data.data()), data.size());
}

} // namespace trace
