// TraceWriter.cpp - HM trace writer implementation (stub)
//
// This is a skeleton implementation. The msgpack/zstd compression
// will be linked against the same libraries used by the Python side.
// Instrumentation hooks will be patched into HM via hm/patches/.

#include "TraceWriter.h"

#include <chrono>
#include <cstring>
#include <iomanip>
#include <sstream>

namespace trace {

static const char MAGIC[] = "HMTRACE";
static const int TRACE_VERSION = 1;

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

    // Write the index trailer
    // (In the real implementation, this writes the compressed picture offsets
    // followed by the 4-byte length trailer, matching the Python TraceReader.)

    m_file.flush();
    m_file.close();
    m_open = false;
}

void TraceWriter::writeHeader(const Header& header) {
    // Stub: real implementation writes msgpack + zstd compressed header
    // preceded by a 4-byte length prefix.
}

void TraceWriter::beginSequence() {}
void TraceWriter::endSequence() {}

void TraceWriter::beginPicture(int poc, int temporal_id,
                               const std::string& slice_type,
                               const std::string& nal_type,
                               int slice_index) {
    m_pictureOffsets.push_back(m_file.tellp());
    // Stub: real implementation begins a msgpack picture record
}

void TraceWriter::endPicture() {
    // Stub: real implementation finalizes and compresses the picture record
}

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
    // Stub: real implementation compresses with zstd then writes
    // with a 4-byte length prefix.
    writeRaw(data.data(), data.size());
}

} // namespace trace
