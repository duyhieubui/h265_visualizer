// TraceWriter.h - HM trace writing interface
//
// Emits normalized trace data (msgpack, optionally zstd-compressed) that the
// Python HEVC Visualizer consumes. The GUI never touches HM internals;
// it only reads the trace produced by this writer.
//
// Binary format (compatible with Python trace_reader.py):
//   "HMTRACE" magic (7 bytes)
//   [4-byte big-endian length][msgpack header dict]
//   per picture: [4-byte big-endian length][msgpack picture dict]
//   [msgpack index dict][4-byte big-endian index length]
//
// Compression: data blocks may be raw msgpack or zstd-compressed.
// The Python reader auto-detects via the zstd magic bytes (0x28 0xB5 0x2F 0xFD).

#ifndef TRACE_WRITER_H
#define TRACE_WRITER_H

#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

namespace trace {

struct Header {
    std::string hm_version;
    std::string mode;          // "decoder" or "encoder"
    std::string bitstream_hash;
    int width;
    int height;
    int bit_depth;
    int chroma_format;
    std::string creation_date;
};

struct MVData {
    int x_qpel;
    int y_qpel;
};

struct PUData {
    int x, y, width, height;
    std::string pred_mode;     // "INTRA", "INTER", "SKIP"
    int inter_dir;             // 0=N/A, 1=L0, 2=L1, 3=Bi
    int ref_idx_l0;
    int ref_idx_l1;
    bool has_mv_l0;
    MVData mv_l0;
    bool has_mv_l1;
    MVData mv_l1;
    int intra_luma_mode;
    int intra_chroma_mode;
    // Inter prediction samples (decoder trace), luma only. Captured in
    // TDecCu::xReconInter after motion compensation. prediction_final is the
    // actual prediction the residual is added to; for uni-prediction the
    // single-list array is also recorded as prediction_l0/l1.
    std::vector<int16_t> prediction_l0;
    std::vector<int16_t> prediction_l1;
    std::vector<int16_t> prediction_final;
};

struct TUData {
    int x, y, width, height;
    int cbf_y, cbf_cb, cbf_cr;
    // Coefficients stored as flat arrays (row-major)
    std::vector<int32_t> coeff_y;
    std::vector<int32_t> coeff_cb;
    std::vector<int32_t> coeff_cr;
    // Reconstruction samples (decoder trace)
    std::vector<int16_t> recon_y;
    std::vector<int16_t> recon_cb;
    std::vector<int16_t> recon_cr;
    // Inverse quantized coefficients (encoder trace)
    std::vector<int16_t> inverse_quant_y;
    std::vector<int16_t> inverse_quant_cb;
    std::vector<int16_t> inverse_quant_cr;
    // Residual samples (encoder trace)
    std::vector<int16_t> residual_y;
    std::vector<int16_t> residual_cb;
    std::vector<int16_t> residual_cr;
    // Prediction samples (decoder trace)
    std::vector<int16_t> prediction_y;
    std::vector<int16_t> prediction_cb;
    std::vector<int16_t> prediction_cr;
};

struct ModeCandidate {
    std::string candidate_type;
    std::string partition_mode;
    int intra_mode;
    int ref_idx;
    MVData* mv;
    int mvp_idx;
    int bits;
    int distortion;
    int sad;
    int satd;
    double rd_lambda;
    double rd_cost;
    int candidate_rank;
    bool selected_flag;

    ModeCandidate() : intra_mode(-1), ref_idx(-1), mv(NULL), mvp_idx(-1),
        bits(0), distortion(0), sad(0), satd(0), rd_lambda(0.0),
        rd_cost(0.0), candidate_rank(0), selected_flag(false) {}
};

// Intra candidate record (encoder trace): one row per intra mode evaluated in
// the first-pass intra search (spec §17). Captured at the SATD-estimation loop
// in TEncSearch::estIntraPredLumaQT. sad/satd are the first-pass distortion
// (SATD via Hadamard when the transform is not bypassed, SAD otherwise).
// prediction holds the predicted luma block for this mode so the GUI can
// render a candidate's prediction when selected.
struct IntraCandidate {
    int intra_mode;
    int sad;
    int satd;
    int bits;
    double rd_lambda;
    double rd_cost;
    int candidate_rank;
    bool selected_flag;
    std::vector<int16_t> prediction;   // luma prediction block (row-major)

    IntraCandidate() : intra_mode(-1), sad(0), satd(0), bits(0),
        rd_lambda(0.0), rd_cost(0.0), candidate_rank(0), selected_flag(false) {}
};

// MVP candidate record (encoder trace): one row per AMVP candidate evaluated
// in TEncSearch::xEstimateMvPredAMVP (spec §16 "MVP candidate", §21 "AMVP").
// template_cost is the template-matching SAD HM used to rank candidates.
struct MvpCandidate {
    int ref_list;          // 0 = L0, 1 = L1
    int ref_idx;
    int mvp_idx;           // candidate index within the AMVP list
    MVData mv;
    int template_cost;     // template matching cost (distortion)
    int candidate_rank;
    bool selected_flag;

    MvpCandidate() : ref_list(-1), ref_idx(-1), mvp_idx(-1),
        template_cost(0), candidate_rank(0), selected_flag(false) {
        mv.x_qpel = 0; mv.y_qpel = 0;
    }
};

// Motion-search candidate record (encoder trace): one point in the integer or
// fractional motion search trajectory (spec §21 "integer/fractional motion
// search", "motion-search candidates"). Captured in TEncSearch::xMotionEstimation
// and xTZSearchHelp whenever the best-so-far cost improves, plus the final
// fractional MV. mv is quarter-pel.
struct MotionCandidate {
    int ref_list;          // 0 = L0, 1 = L1
    int ref_idx;
    MVData mv;             // quarter-pel
    int cost;              // search metric (SAD + MV bits for integer points,
                           // fractional cost for the final point)
    int stage;             // 0 = integer search, 1 = fractional/final
    int candidate_rank;
    bool selected_flag;

    MotionCandidate() : ref_list(-1), ref_idx(-1), cost(0), stage(0),
        candidate_rank(0), selected_flag(false) {
        mv.x_qpel = 0; mv.y_qpel = 0;
    }
};

// RDOQ decision record (encoder trace): one row per TU+component that went
// through quantization (spec §21 "RDOQ"). Captured in TComTrQuant::xQuant.
// rdoq_applied tells whether rate-distortion-optimized quantization was used
// for this block; nnz is the resulting non-zero coefficient count and abs_sum
// the sum of absolute levels.
struct RdoqData {
    int x, y, width, height;   // luma TU region (frame coords)
    int component;             // 0 = luma, 1 = Cb, 2 = Cr
    bool rdoq_applied;
    int nnz;
    int abs_sum;

    RdoqData() : x(0), y(0), width(0), height(0), component(-1),
        rdoq_applied(false), nnz(0), abs_sum(0) {}
};

struct CUData {
    int x, y, width, height;
    int depth;
    int qp;
    bool skip_flag;
    bool merge_flag;
    std::string pred_mode;
    std::vector<PUData> pus;
    std::vector<TUData> tus;
    std::vector<CUData> children;
    std::vector<ModeCandidate> mode_candidates;
    std::vector<IntraCandidate> intra_candidates;
    std::vector<MvpCandidate> mvp_candidates;
    std::vector<MotionCandidate> motion_candidates;
    std::vector<RdoqData> rdoq_data;
    // Original samples (encoder trace)
    std::vector<int16_t> original_y;
    std::vector<int16_t> original_cb;
    std::vector<int16_t> original_cr;
};

struct CTUData {
    int address;
    int x, y, width, height;
    std::vector<CUData> cus;
};

struct PictureData {
    int poc;
    int temporal_id;
    std::string slice_type;
    std::string nal_type;
    int slice_index;
    int width, height, bit_depth;
    std::string creation_date;
    std::vector<CTUData> ctus;
};

class TraceWriter {
public:
    TraceWriter();
    ~TraceWriter();

    bool open(const std::string& path);
    void close();

    // Metadata set by the host app before the first picture is written;
    // the header is flushed lazily on the first writePicture() call so the
    // decoder can fill width/height from the SPS once it is parsed.
    void setMetadata(const std::string& hmVersion, const std::string& mode,
                     const std::string& bitstreamHash);

    void writeHeader(const Header& header);
    void writePicture(const PictureData& pic);

private:
    void flushHeaderIfNeeded();

    std::ofstream m_file;
    bool m_open;
    bool m_headerWritten;
    Header m_header;
    std::vector<uint32_t> m_pictureOffsets;

    // Msgpack buffer
    class Buffer;
    void writeRaw(const void* data, size_t size);
    void writeBlock(const std::vector<uint8_t>& data);
};

} // namespace trace

#endif // TRACE_WRITER_H
