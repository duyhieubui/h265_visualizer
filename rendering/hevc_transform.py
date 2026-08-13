"""HEVC inverse quantization and inverse transform (Python implementation).

Computes inverse-quantized coefficients and pixel-domain residual from
quantized coefficients, matching HM-18.0's TComTrQuant for 8-bit 4:2:0
with flat scaling list (no custom scaling list).
"""

from __future__ import annotations

import numpy as np

_INV_QUANT_SCALES = [40, 45, 51, 57, 64, 72]
_IQUANT_SHIFT = 6
_MAX_LOG2_TR_DYNAMIC_RANGE = 15
_TRANSFORM_MATRIX_SHIFT_INV = 6
_TRANSFORM_MATRIX_SHIFT_FWD = 6

_CHROMA_QP_MAP_420 = [
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29,
    29, 30, 31, 32, 33, 33, 34, 34, 35, 35, 36, 36, 37, 37,
    38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51,
]


def _make_dct4(a, b, c):
    return np.array([
        [a,  a,  a,  a],
        [b,  c, -c, -b],
        [a, -a, -a,  a],
        [c, -b,  b, -c],
    ], dtype=np.float64)


def _make_dst4(a, b, c, d):
    return np.array([
        [a,  b,  c,  d],
        [c,  c,  0, -c],
        [d, -a, -c,  b],
        [b, -d,  c, -a],
    ], dtype=np.float64)


def _make_dct8(a, b, c, d, e, f, g):
    return np.array([
        [a,  a,  a,  a,  a,  a,  a,  a],
        [d,  e,  f,  g, -g, -f, -e, -d],
        [b,  c, -c, -b, -b, -c,  c,  b],
        [e, -g, -d, -f,  f,  d,  g, -e],
        [a, -a, -a,  a,  a, -a, -a,  a],
        [f, -d,  g,  e, -e, -g,  d, -f],
        [c, -b,  b, -c, -c,  b, -b,  c],
        [g, -f,  e, -d,  d, -e,  f, -g],
    ], dtype=np.float64)


def _make_dct16(vals):
    a, b, c, d, e, f, g, h, i, j, k, l, m, n, o = vals
    return np.array([
        [a,a,a,a,a,a,a,a,a,a,a,a,a,a,a,a],
        [h,i,j,k,l,m,n,o,-o,-n,-m,-l,-k,-j,-i,-h],
        [d,e,f,g,-g,-f,-e,-d,-d,-e,-f,-g,g,f,e,d],
        [i,l,o,-m,-j,-h,-k,-n,n,k,h,j,m,-o,-l,-i],
        [b,c,-c,-b,-b,-c,c,b,b,c,-c,-b,-b,-c,c,b],
        [j,o,-k,-i,-n,l,h,m,-m,-h,-l,n,i,k,-o,-j],
        [e,-g,-d,-f,f,d,g,-e,-e,g,d,f,-f,-d,-g,e],
        [k,-m,-i,o,h,n,-j,-l,l,j,-n,-h,-o,i,m,-k],
        [a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a],
        [l,-j,-n,h,-o,-i,m,k,-k,-m,i,o,-h,n,j,-l],
        [f,-d,g,e,-e,-g,d,-f,-f,d,-g,-e,e,g,-d,f],
        [m,-h,l,n,-i,k,o,-j,j,-o,-k,i,-n,-l,h,-m],
        [c,-b,b,-c,-c,b,-b,c,c,-b,b,-c,-c,b,-b,c],
        [n,-k,h,-j,m,o,-l,i,-i,l,-o,-m,j,-h,k,-n],
        [g,-f,e,-d,d,-e,f,-g,-g,f,-e,d,-d,e,-f,g],
        [o,-n,m,-l,k,-j,i,-h,h,-i,j,-k,l,-m,n,-o],
    ], dtype=np.float64)


def _make_dct32(vals):
    a,b,c,d,e,f,g,h,i,j,k,l,m,n,o = vals[:15]
    p,q,r,s,t,u,v,w,x,y,z,A,B,C,D,E = vals[15:]
    return np.array([
        [a]*32,
        [p,q,r,s,t,u,v,w,x,y,z,A,B,C,D,E,-E,-D,-C,-B,-A,-z,-y,-x,-w,-v,-u,-t,-s,-r,-q,-p],
        [h,i,j,k,l,m,n,o,-o,-n,-m,-l,-k,-j,-i,-h,-h,-i,-j,-k,-l,-m,-n,-o,o,n,m,l,k,j,i,h],
        [q,t,w,z,C,-E,-B,-y,-v,-s,-p,-r,-u,-x,-A,-D,D,A,x,u,r,p,s,v,y,B,E,-C,-z,-w,-t,-q],
        [d,e,f,g,-g,-f,-e,-d,-d,-e,-f,-g,g,f,e,d,d,e,f,g,-g,-f,-e,-d,-d,-e,-f,-g,g,f,e,d],
        [r,w,B,-D,-y,-t,-p,-u,-z,-E,A,v,q,s,x,C,-C,-x,-s,-q,-v,-A,E,z,u,p,t,y,D,-B,-w,-r],
        [i,l,o,-m,-j,-h,-k,-n,n,k,h,j,m,-o,-l,-i,-i,-l,-o,m,j,h,k,n,-n,-k,-h,-j,-m,o,l,i],
        [s,z,-D,-w,-p,-v,-C,A,t,r,y,-E,-x,-q,-u,-B,B,u,q,x,E,-y,-r,-t,-A,C,v,p,w,D,-z,-s],
        [b,c,-c,-b,-b,-c,c,b,b,c,-c,-b,-b,-c,c,b,b,c,-c,-b,-b,-c,c,b,b,c,-c,-b,-b,-c,c,b],
        [t,C,-y,-p,-x,D,u,s,B,-z,-q,-w,E,v,r,A,-A,-r,-v,-E,w,q,z,-B,-s,-u,-D,x,p,y,-C,-t],
        [j,o,-k,-i,-n,l,h,m,-m,-h,-l,n,i,k,-o,-j,-j,-o,k,i,n,-l,-h,-m,m,h,l,-n,-i,-k,o,j],
        [u,-E,-t,-v,D,s,w,-C,-r,-x,B,q,y,-A,-p,-z,z,p,A,-y,-q,-B,x,r,C,-w,-s,-D,v,t,E,-u],
        [e,-g,-d,-f,f,d,g,-e,-e,g,d,f,-f,-d,-g,e,e,-g,-d,-f,f,d,g,-e,-e,g,d,f,-f,-d,-g,e],
        [v,-B,-p,-C,u,w,-A,-q,-D,t,x,-z,-r,-E,s,y,-y,-s,E,r,z,-x,-t,D,q,A,-w,-u,C,p,B,-v],
        [k,-m,-i,o,h,n,-j,-l,l,j,-n,-h,-o,i,m,-k,-k,m,i,-o,-h,-n,j,l,-l,-j,n,h,o,-i,-m,k],
        [w,-y,-u,A,s,-C,-q,E,p,D,-r,-B,t,z,-v,-x,x,v,-z,-t,B,r,-D,-p,-E,q,C,-s,-A,u,y,-w],
        [a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a,a,-a,-a,a],
        [x,-v,-z,t,B,-r,-D,p,-E,-q,C,s,-A,-u,y,w,-w,-y,u,A,-s,-C,q,E,-p,D,r,-B,-t,z,v,-x],
        [l,-j,-n,h,-o,-i,m,k,-k,-m,i,o,-h,n,j,-l,-l,j,n,-h,o,i,-m,-k,k,m,-i,-o,h,-n,-j,l],
        [y,-s,-E,r,-z,-x,t,D,-q,A,w,-u,-C,p,-B,-v,v,B,-p,C,u,-w,-A,q,-D,-t,x,z,-r,E,s,-y],
        [f,-d,g,e,-e,-g,d,-f,-f,d,-g,-e,e,g,-d,f,f,-d,g,e,-e,-g,d,-f,-f,d,-g,-e,e,g,-d,f],
        [z,-p,A,y,-q,B,x,-r,C,w,-s,D,v,-t,E,u,-u,-E,t,-v,-D,s,-w,-C,r,-x,-B,q,-y,-A,p,-z],
        [m,-h,l,n,-i,k,o,-j,j,-o,-k,i,-n,-l,h,-m,-m,h,-l,-n,i,-k,-o,j,-j,o,k,-i,n,l,-h,m],
        [A,-r,v,-E,-w,q,-z,-B,s,-u,D,x,-p,y,C,-t,t,-C,-y,p,-x,-D,u,-s,B,z,-q,w,E,-v,r,-A],
        [c,-b,b,-c,-c,b,-b,c,c,-b,b,-c,-c,b,-b,c,c,-b,b,-c,-c,b,-b,c,c,-b,b,-c,-c,b,-b,c],
        [B,-u,q,-x,E,y,-r,t,-A,-C,v,-p,w,-D,-z,s,-s,z,D,-w,p,-v,C,A,-t,r,-y,-E,x,-q,u,-B],
        [n,-k,h,-j,m,o,-l,i,-i,l,-o,-m,j,-h,k,-n,-n,k,-h,j,-m,-o,l,-i,i,-l,o,m,-j,h,-k,n],
        [C,-x,s,-q,v,-A,-E,z,-u,p,-t,y,-D,-B,w,-r,r,-w,B,D,-y,t,-p,u,-z,E,A,-v,q,-s,x,-C],
        [g,-f,e,-d,d,-e,f,-g,-g,f,-e,d,-d,e,-f,g,g,-f,e,-d,d,-e,f,-g,-g,f,-e,d,-d,e,-f,g],
        [D,-A,x,-u,r,-p,s,-v,y,-B,E,C,-z,w,-t,q,-q,t,-w,z,-C,-E,B,-y,v,-s,p,-r,u,-x,A,-D],
        [o,-n,m,-l,k,-j,i,-h,h,-i,j,-k,l,-m,n,-o,-o,n,-m,l,-k,j,-i,h,-h,i,-j,k,-l,m,-n,o],
        [E,-D,C,-B,A,-z,y,-x,w,-v,u,-t,s,-r,q,-p,p,-q,r,-s,t,-u,v,-w,x,-y,z,-A,B,-C,D,-E],
    ], dtype=np.float64)


_DCT_COEFFS_4 = (64, 83, 36)
_DCT_COEFFS_8 = (64, 83, 36, 89, 75, 50, 18)
_DCT_COEFFS_16 = (64, 83, 36, 89, 75, 50, 18, 90, 87, 80, 70, 57, 43, 25, 9)
_DCT_COEFFS_32 = (
    64, 83, 36, 89, 75, 50, 18, 90, 87, 80, 70, 57, 43, 25, 9,
    90, 90, 88, 85, 82, 78, 73, 67, 61, 54, 46, 38, 31, 22, 13, 4,
)
_DST_COEFFS_4 = (29, 55, 74, 84)

_DCT_MATRICES: dict[int, np.ndarray] = {}
_DST_MATRIX_4: np.ndarray | None = None


def _get_dct_matrix(size: int) -> np.ndarray:
    if size not in _DCT_MATRICES:
        if size == 4:
            _DCT_MATRICES[size] = _make_dct4(*_DCT_COEFFS_4)
        elif size == 8:
            _DCT_MATRICES[size] = _make_dct8(*_DCT_COEFFS_8)
        elif size == 16:
            _DCT_MATRICES[size] = _make_dct16(_DCT_COEFFS_16)
        elif size == 32:
            _DCT_MATRICES[size] = _make_dct32(_DCT_COEFFS_32)
    return _DCT_MATRICES[size]


def _get_dst_matrix_4() -> np.ndarray:
    global _DST_MATRIX_4
    if _DST_MATRIX_4 is None:
        _DST_MATRIX_4 = _make_dst4(*_DST_COEFFS_4)
    return _DST_MATRIX_4


def _compute_base_qp(qp: int, bit_depth: int, is_chroma: bool) -> int:
    # Matches HM: qpBdOffset = 6 * (bitDepth - 8); 0 for 8-bit content.
    qp_bd_offset = 6 * (bit_depth - 8)
    if not is_chroma:
        return qp + qp_bd_offset
    qpi = max(-qp_bd_offset, min(57, qp))
    if qpi < 0:
        return qpi + qp_bd_offset
    return _CHROMA_QP_MAP_420[qpi] + qp_bd_offset


def inverse_quantize(
    coeffs: np.ndarray,
    qp: int,
    bit_depth: int,
    is_chroma: bool = False,
) -> np.ndarray:
    """Apply HEVC inverse quantization to transform-domain coefficients.

    Returns the de-quantized coefficients (still in transform domain,
    before inverse DCT/DST).
    """
    if coeffs is None or coeffs.size == 0:
        return np.array([])

    h, w = coeffs.shape
    log2_tr_size = int(np.log2(max(h, w)))

    base_qp = _compute_base_qp(qp, bit_depth, is_chroma)
    per = base_qp // 6
    rem = base_qp % 6

    i_transform_shift = _MAX_LOG2_TR_DYNAMIC_RANGE - bit_depth - log2_tr_size
    right_shift = _IQUANT_SHIFT - (i_transform_shift + per)

    scale = _INV_QUANT_SCALES[rem]
    coeffs_i = coeffs.astype(np.int64)

    if right_shift > 0:
        i_add = 1 << (right_shift - 1)
        result = (coeffs_i * scale + i_add) >> right_shift
    elif right_shift < 0:
        result = (coeffs_i * scale) << (-right_shift)
    else:
        result = coeffs_i * scale

    return np.clip(result, -32768, 32767).astype(np.int16)


def inverse_transform(
    coeffs: np.ndarray,
    bit_depth: int,
    use_dst: bool = False,
) -> np.ndarray:
    """Apply HEVC inverse transform (DCT-II or DST-VII for 4x4).

    Returns the pixel-domain residual samples.
    """
    if coeffs is None or coeffs.size == 0:
        return np.array([])

    h, w = coeffs.shape
    size = max(h, w)

    if size == 4 and use_dst:
        t = _get_dst_matrix_4()
    else:
        t = _get_dct_matrix(size)

    shift_1st = _TRANSFORM_MATRIX_SHIFT_INV + 1
    shift_2nd = (_TRANSFORM_MATRIX_SHIFT_INV + _MAX_LOG2_TR_DYNAMIC_RANGE - 1) - bit_depth

    c = coeffs.astype(np.float64)

    tmp = t.T @ c
    if shift_1st > 0:
        tmp = np.floor((tmp + (1 << (shift_1st - 1))) / (1 << shift_1st))
    tmp = np.clip(tmp, -(1 << _MAX_LOG2_TR_DYNAMIC_RANGE), (1 << _MAX_LOG2_TR_DYNAMIC_RANGE) - 1)

    block = tmp @ t
    if shift_2nd > 0:
        block = np.floor((block + (1 << (shift_2nd - 1))) / (1 << shift_2nd))

    return block.astype(np.int16)


def forward_transform(
    residual: np.ndarray,
    bit_depth: int,
    use_dst: bool = False,
) -> np.ndarray:
    """Apply HEVC forward transform (DCT-II or DST-VII for 4x4).

    Returns transform-domain coefficients (pre-quantization).
    """
    if residual is None or residual.size == 0:
        return np.array([])

    h, w = residual.shape
    size = max(h, w)

    if size == 4 and use_dst:
        t = _get_dst_matrix_4()
    else:
        t = _get_dct_matrix(size)

    log2_w = int(np.log2(w))
    log2_h = int(np.log2(h))

    shift_1st = (log2_w + bit_depth + _TRANSFORM_MATRIX_SHIFT_FWD) - _MAX_LOG2_TR_DYNAMIC_RANGE
    shift_2nd = log2_h + _TRANSFORM_MATRIX_SHIFT_FWD

    b = residual.astype(np.float64)

    tmp = b @ t.T
    if shift_1st > 0:
        tmp = np.floor((tmp + (1 << (shift_1st - 1))) / (1 << shift_1st))

    coeff = t @ tmp
    if shift_2nd > 0:
        coeff = np.floor((coeff + (1 << (shift_2nd - 1))) / (1 << shift_2nd))

    return coeff.astype(np.int32)


def reconstruct(
    prediction: np.ndarray,
    residual: np.ndarray,
    bit_depth: int,
) -> np.ndarray:
    """Compute HEVC reconstruction samples: Clip3(0, max, pred + residual).

    Mirrors HM reconstruction, where only the sum is clipped to the sample
    range; the residual itself may exceed [0, max].
    """
    if prediction is None or residual is None:
        return np.array([])
    max_val = (1 << bit_depth) - 1
    return np.clip(
        prediction.astype(np.int64) + residual.astype(np.int64),
        0,
        max_val,
    ).astype(np.int16)
