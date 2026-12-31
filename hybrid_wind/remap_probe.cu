// Benchmark only. Build with -ffp-contract=off (CPU) or --fmad=false (CUDA).
#include <cmath>
#include <initializer_list>
using std::isfinite;
#ifdef __CUDACC__
#include <cuda_runtime.h>
#define DEVICE __device__
#else
#define DEVICE
#endif

DEVICE double clip(double x, double a, double b) {
    return x < a ? a : x > b ? b : x;
}

DEVICE double level(const double* geom, int n, int j, bool wind) {
    return wind ? 0.5 * (geom[j+n] + geom[j]) : geom[j];
}

// One column owns its stencil. Heights are strictly increasing in this pilot.
DEVICE bool column(int i, int n, int nz, int nt, bool wind, const double* geom,
                   const double* data, const double* target, double* out) {
    const int end = i + n*(nz-1);
    int lo = i;
    if (wind && target[i] > geom[i]+1.) {
        while (lo < end && level(geom,n,lo,true) <= target[i]) lo += n;
    }
    target += wind ? n : 0;
    if (lo == end || target[i+n*(nt-1)] > level(geom,n,end,wind)) return false;
    double a = data[lo], b = a;
    for (int j=lo; j<=end; j+=n) {
        double v = data[j];
        if (!isfinite(v)) return false;
        a = v < a ? v : a;
        b = v > b ? v : b;
    }
    for (int j=i; j<nt*n; j+=n) {
        const double h = target[j];
        while (lo+n < end && level(geom,n,lo+n,wind) <= h) lo += n;
        const double z = level(geom,n,lo,wind);
        double slope = (data[lo+n]-data[lo]) / (level(geom,n,lo+n,wind)-z);
        if (h < z) slope = wind ? clip(slope,-0.02,0.02) : 0.;
        out[j] = clip(data[lo]+(h-z)*slope,a,b);
    }
    return true;
}

#ifndef __CUDACC__
extern "C" int vertical(int n, int nz, int nt, int wind, const double* geom,
                        const double* data, const double* target, double* out) {
    for (int i=0; i<n; ++i)
        if (!column(i,n,nz,nt,wind,geom,data,target,out)) return 1;
    return 0;
}
#else
__global__ void horizontal(int n, int nz, int d, int ns, int wind, const double* src,
                           const long long* ix, const double* weights, double* data) {
    int i = blockIdx.x*blockDim.x+threadIdx.x;
    if (i >= n) return;
    int k = blockIdx.y;
    double sum=0., a=INFINITY, b=-INFINITY;
    for (int j=i*d; j<(i+1)*d; ++j) {
        double v = src[k*ns+ix[j]];
        sum += v*weights[j];
        a = v < a ? v : a;
        b = v > b ? v : b;
    }
    data[k*n+i] = wind ? clip(sum,a,b) : sum;
}

__global__ void vertical(int n, int nz, int nt, int wind, const double* geom,
                         const double* data, const double* target, double* out, int* bad) {
    int i = blockIdx.x*blockDim.x+threadIdx.x;
    if (i < n && !column(i,n,nz,nt,wind,geom,data,target,out)) atomicExch(bad,1);
}

// Include allocations, transfers and synchronization in the measured path.
// A failed CUDA call terminates this single-use benchmark process.
#define CHECK(call) do { cudaError_t e=(call); if(e!=cudaSuccess) return int(e); } while(0)
#define UPLOAD(name,host,count) CHECK(cudaMalloc(&name,sizeof(*name)*(count))); \
    CHECK(cudaMemcpy(name,host,sizeof(*name)*(count),cudaMemcpyHostToDevice))
extern "C" int remap(int n, int nz, int nt, int wind, int d, int ns, const double* geom,
                     const double* src, const double* target, double* out,
                     const long long* ix, const double* weights) {
    double *g,*s,*t,*y,*w,*data;
    long long* index;
    int *bad, error=0;
    UPLOAD(g,geom,n*(nz+wind));
    UPLOAD(s,src,nz*ns);
    UPLOAD(t,target,n*(nt+wind));
    UPLOAD(index,ix,n*d);
    UPLOAD(w,weights,n*d);
    UPLOAD(bad,&error,1);
    CHECK(cudaMalloc(&data,sizeof(double)*n*nz));
    CHECK(cudaMalloc(&y,sizeof(double)*n*nt));
    int blocks=(n+127)/128;
    horizontal<<<dim3(blocks,nz),128>>>(n,nz,d,ns,wind,s,index,w,data);
    CHECK(cudaGetLastError());
    vertical<<<blocks,128>>>(n,nz,nt,wind,g,data,t,y,bad);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(out,y,sizeof(double)*n*nt,cudaMemcpyDeviceToHost));
    CHECK(cudaMemcpy(&error,bad,sizeof(int),cudaMemcpyDeviceToHost));
    CHECK(cudaFree(index));
    CHECK(cudaFree(bad));
    for (double* p : {g,s,t,y,w,data}) CHECK(cudaFree(p));
    return error ? -1 : 0;
}
#endif
