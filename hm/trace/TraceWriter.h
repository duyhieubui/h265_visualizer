// TraceWriter.h - HM trace writing interface
//
// Emits normalized trace data (msgpack + zstd) that the Python
// HEVC Visualizer consumes. The GUI never touches HM internals;
// it only reads the trace produced by this writer.
//
// This is a stub to be compiled against HM-18.0. The actual
// instrumentation points will be added via hm/patches/*.patch.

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

class TraceWriter {
public:
    TraceWriter();
    ~TraceWriter();

    bool open(const std::string& path);
    void close();

    void writeHeader(const Header& header);

    // Sequence level
    void beginSequence();
    void endSequence();

    // Picture level
    void beginPicture(int poc, int temporal_id, const std::string& slice_type,
                      const std::string& nal_type, int slice_index);
    void endPicture();

    // Slice level
    void beginSlice(int slice_type);
    void endSlice();

    // CTU level
    void beginCTU(int address, int x, int y, int width, int height);
    void endCTU();

    // CU level
    void beginCU(int x, int y, int width, int height, int depth, int qp);
    void endCU();

    // PU level
    void beginPU(int x, int y, int width, int height, const std::string& pred_mode);
    void endPU();

    // TU level
    void beginTU(int x, int y, int width, int height);
    void endTU();

    // Data writers
    void writeMotionVector(int x_qpel, int y_qpel, int list_idx);
    void writeReferenceInfo(int ref_idx, int list_idx);
    void writePrediction(const std::vector<int16_t>& samples, int list_idx);
    void writeResidual(const std::vector<int16_t>& samples);
    void writeTransformCoeff(const std::vector<int16_t>& coeff, int component);
    void writeQuantizedCoeff(const std::vector<int16_t>& coeff, int component);
    void writeInverseQuantizedCoeff(const std::vector<int16_t>& coeff, int component);
    void writeInverseTransformResidual(const std::vector<int16_t>& residual);
    void writeReconstruction(const std::vector<int16_t>& samples);
    void writeReconstructedYUV(const std::vector<uint8_t>& y,
                               const std::vector<uint8_t>& cb,
                               const std::vector<uint8_t>& cr);

    // Encoder-only
    void writeModeCandidate(const std::string& candidate_type,
                            const std::string& partition_mode,
                            int intra_mode, int ref_idx,
                            int mv_x, int mv_y, int mvp_idx,
                            int bits, int distortion,
                            int sad, int satd, double lambda,
                            double rd_cost, int rank, bool selected);
    void writeSelectedMode(const std::string& mode);

private:
    std::ofstream m_file;
    bool m_open;
    std::vector<size_t> m_pictureOffsets;

    void writeRaw(const void* data, size_t size);
    void writeCompressed(const std::vector<uint8_t>& data);
};

} // namespace trace

#endif // TRACE_WRITER_H
