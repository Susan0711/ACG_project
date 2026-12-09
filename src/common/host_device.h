#pragma once
#ifdef __CUDACC__
#define ACG_HD __host__ __device__
#else
#define ACG_HD
#endif
