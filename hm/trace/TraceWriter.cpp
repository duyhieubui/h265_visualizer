// TraceWriter.cpp - HM trace writer implementation
//
// Emits normalized trace data (msgpack + zstd) that the Python
// HEVC Visualizer consumes. Linked into TLibCommon via CMake patch.
//
// Requires: msgpack-c (https://github.com/msgpack/msgpack-c) and
// libzstd (https://github.com/facebook/zstd) linked at build time.
//
// Build integration (add to HM CMake):
//   find_package(msgpack REQUIRED)
//   find_package(ZSTD REQUIRED)
//   target_link_libraries(TLibCommon msgpackc ZSTD::ZSTD)

#include "TraceWriter.h"

#include <algorithm>
#include <cstring>
#include <sstream>
#include <vector>

// Forward declarations for msgpack + zstd
// In a real build, these would come from the msgpack-c and libzstd headers.
// For now, we use a simplified binary format that the Python reader can parse.

namespace trace {

static const char MAGIC[] = "HMTRACE";
static const int TRACE_VERSION = 1;

// Simple msgpack-like encoder (minimal subset)
class Buffer {
public:
    void write_bytes(const void* data, size_t len) {
        const uint8_t* p = static_cast<const uint8_t*>(data);
        m_data.insert(m_data.end(), p, p + len);
    }
    void write_u8(uint8_t v) { m_data.push_back(v); }
    void write_u16(uint16_t v) {
        m_data.push_back(0xCD); // msgpack uint16
        m_data.push_back((v >> 8) & 0xFF);
        m_data.push_back(v & 0xFF);
    }
    void write_u32(uint32_t v) {
        m_data.push_back(0xCE); // msgpack uint32
        for (int i = 3; i >= 0; i--)
            m_data.push_back((v >> (i * 8)) & 0xFF);
    }
    void write_i32(int32_t v) {
        m_data.push_back(0xD2); // msgpack int32
        uint32_t u = static_cast<uint32_t>(v);
        for (int i = 3; i >= 0; i--)
            m_data.push_back((u >> (i * 8)) & 0xFF);
    }
    void write_f64(double v) {
        m_data.push_back(0xCB); // msgpack float64
        uint64_t u;
        std::memcpy(&u, &v, sizeof(u));
        for (int i = 7; i >= 0; i--)
            m_data.push_back((u >> (i * 8)) & 0xFF);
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
    void write_nil() { m_data.push_back(0xC0); }

    // Map header
    void write_map_header(size_t n) {
        if (n < 16) {
            m_data.push_back(0x80 | static_cast<uint8_t>(n));
        } else {
            m_data.push_back(0xDE);
            m_data.push_back((n >> 8) & 0xFF);
            m_data.push_back(n & 0xFF);
        }
    }

    const std::vector<uint8_t>& data() const { return m_data; }
    void clear() { m_data.clear(); }

private:
    std::vector<uint8_t> m_data;
};

// Minimal zstd stub — in production, link against libzstd
// For now, store uncompressed with a marker byte
static std::vector<uint8_t> compress(const std::vector<uint8_t>& input) {
    // TODO: Replace with actual zstd compression
    // std::vector<uint8_t> out(ZSTD_compressBound(input.size()));
    // size_t sz = ZSTD_compress(out.data(), out.size(), input.data(), input.size(), 3);
    // out.resize(sz);
    // return out;
    std::vector<uint8_t> out;
    out.push_back(0x00); // compression marker: 0 = uncompressed
    out.insert(out.end(), input.begin(), input.end());
    return out;
}

static std::vector<uint8_t> decompress(const std::vector<uint8_t>& input) {
    if (input.empty()) return {};
    // if (input[0] == 0x00) { uncompressed
    if (input[0] == 0x00) {
        return std::vector<uint8_t>(input.begin() + 1, input.end());
    }
    // TODO: actual zstd decompression
    return std::vector<uint8_t>(input.begin() + 1, input.end());
}

TraceWriter::TraceWriter() : m_open(false) {}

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

void TraceWriter::close() {
    if (!m_open) return;

    // Write the index trailer: [compressed_index_data][4-byte length]
    Buffer idx_buf;
    idx_buf.write_map_header(1);
    idx_buf.write_str("picture_offsets");
    // Write array header
    size_t n = m_pictureOffsets.size();
    if (n < 16) {
        idx_buf.write_u8(0x90 | static_cast<uint8_t>(n));
    } else {
        idx_buf.write_u8(0xDC);
        idx_buf.write_u16(static_cast<uint16_t>(n));
    }
    for (size_t off : m_pictureOffsets) {
        idx_buf.write_u32(static_cast<uint32_t>(off));
    }

    auto compressed = compress(idx_buf.data());
    m_file.write(reinterpret_cast<const char*>(compressed.data()), compressed.size());

    uint32_t idx_len = static_cast<uint32_t>(compressed.size());
    for (int i = 3; i >= 0; i--)
        m_file.put((idx_len >> (i * 8)) & 0xFF);

    m_file.flush();
    m_file.close();
    m_open = false;
}

void TraceWriter::writeHeader(const Header& header) {
    Buffer buf;
    buf.write_map_header(10);
    buf.write_str("magic");            buf.write_str(MAGIC);
    buf.write_str("version");          buf.write_u32(TRACE_VERSION);
    buf.write_str("hm_version");       buf.write_str(header.hm_version);
    buf.write_str("mode");             buf.write_str(header.mode);
    buf.write_str("bitstream_hash");   buf.write_str(header.bitstream_hash);
    buf.write_str("width");            buf.write_u32(header.width);
    buf.write_str("height");           buf.write_u32(header.height);
    buf.write_str("bit_depth");        buf.write_u32(header.bit_depth);
    buf.write_str("chroma_format");    buf.write_u32(header.chroma_format);
    buf.write_str("creation_date");    buf.write_str(header.creation_date);

    auto compressed = compress(buf.data());

    // Write: [4-byte length][compressed data]
    uint32_t len = static_cast<uint32_t>(compressed.size());
    for (int i = 3; i >= 0; i--)
        m_file.put((len >> (i * 8)) & 0xFF);
    m_file.write(reinterpret_cast<const char*>(compressed.data()), compressed.size());
}

void TraceWriter::beginSequence() {}
void TraceWriter::endSequence() {}

void TraceWriter::beginPicture(int poc, int temporal_id,
                               const std::string& slice_type,
                               const std::string& nal_type,
                               int slice_index) {
    m_pictureOffsets.push_back(static_cast<size_t>(m_file.tellp()));

    Buffer buf;
    buf.write_map_header(6);
    buf.write_str("poc");           buf.write_i32(poc);
    buf.write_str("temporal_id");   buf.write_i32(temporal_id);
    buf.write_str("slice_type");    buf.write_str(slice_type);
    buf.write_str("nal_type");      buf.write_str(nal_type);
    buf.write_str("slice_index");   buf.write_i32(slice_index);
    buf.write_str("ctus");
    // Empty CTU array for now — will be filled by beginCTU/endCTU calls
    buf.write_u8(0x90); // empty fixarray

    auto compressed = compress(buf.data());

    // Write: [4-byte length][compressed data]
    uint32_t len = static_cast<uint32_t>(compressed.size());
    for (int i = 3; i >= 0; i--)
        m_file.put((len >> (i * 8)) & 0xFF);
    m_file.write(reinterpret_cast<const char*>(compressed.data()), compressed.size());
}

void TraceWriter::endPicture() {}

void TraceWriter::beginSlice(int slice_type) {}
void TraceWriter::endSlice() {}

void TraceWriter::beginCTU(int address, int x, int y, int width, int height) {}
void TraceWriter::endCTU() {}

void TraceWriter::beginCU(int x, int y, int width, int height, int depth, int qp) {}
void TraceWriter::endCU() {}

void TraceWriter::beginPU(int x, int y, int width, int height,
                          const std::string& pred_mode) {}
void TraceWriter::endPU() {}

void TraceWriter::beginTU(int x, int y, int width, int height) {}
void TraceWriter::endTU() {}

void TraceWriter::writeMotionVector(int x_qpel, int y_qpel, int list_idx) {}
void TraceWriter::writeReferenceInfo(int ref_idx, int list_idx) {}
void TraceWriter::writePrediction(const std::vector<int16_t>& samples, int list_idx) {}
void TraceWriter::writeResidual(const std::vector<int16_t>& samples) {}
void TraceWriter::writeTransformCoeff(const std::vector<int16_t>& coeff, int component) {}
void TraceWriter::writeQuantizedCoeff(const std::vector<int16_t>& coeff, int component) {}
void TraceWriter::writeInverseQuantizedCoeff(const std::vector<int16_t>& coeff, int component) {}
void TraceWriter::writeInverseTransformResidual(const std::vector<int16_t>& residual) {}
void TraceWriter::writeReconstruction(const std::vector<int16_t>& samples) {}
void TraceWriter::writeReconstructedYUV(const std::vector<uint8_t>& y,
                                        const std::vector<uint8_t>& cb,
                                        const std::vector<uint8_t>& cr) {}

void TraceWriter::writeModeCandidate(const std::string& candidate_type,
                                     const std::string& partition_mode,
                                     int intra_mode, int ref_idx,
                                     int mv_x, int mv_y, int mvp_idx,
                                     int bits, int distortion,
                                     int sad, int satd, double lambda,
                                     double rd_cost, int rank, bool selected) {}

void TraceWriter::writeSelectedMode(const std::string& mode) {}

void TraceWriter::writeRaw(const void* data, size_t size) {
    if (m_open) {
        m_file.write(static_cast<const char*>(data), size);
    }
}

void TraceWriter::writeCompressed(const std::vector<uint8_t>& data) {
    writeRaw(data.data(), data.size());
}

} // namespace trace
