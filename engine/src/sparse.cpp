// Jacobi-preconditioned conjugate gradients for the regularized grain graph (MIT).
#include <algorithm>
#include <cmath>
#include <vector>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
API int vp_solve_graph(int n,int m,const int*owners_a,const int*owners_b,const double*h,
    double regularizer,const double*rhs,double tolerance,int max_iterations,double*out,int*iterations) {
    if(n<1||regularizer<=0||tolerance<=0)return 2;
    std::vector<double>diag(n,regularizer),r(rhs,rhs+n),z(n),p(n),ap(n);
    for(int e=0;e<m;++e) {
        int a=owners_a[e],b=owners_b[e];if(a<0||b<0||a>=n||b>=n||h[e]<0||!std::isfinite(h[e]))return 2;
        diag[a]+=h[e];diag[b]+=h[e];
    }
    double initial=0,rz=0;for(int i=0;i<n;++i){out[i]=0;initial+=r[i]*r[i];z[i]=r[i]/diag[i];p[i]=z[i];rz+=r[i]*z[i];}
    *iterations=0;if(initial==0)return 0;
    double bound=initial*tolerance*tolerance;
    for(int iteration=0;iteration<max_iterations;++iteration) {
        for(int i=0;i<n;++i)ap[i]=regularizer*p[i];
        for(int e=0;e<m;++e){int a=owners_a[e],b=owners_b[e];double q=h[e]*(p[a]-p[b]);ap[a]+=q;ap[b]-=q;}
        double pap=0;for(int i=0;i<n;++i)pap+=p[i]*ap[i];
        if(pap<=0||!std::isfinite(pap))return 3;
        double alpha=rz/pap,residual=0;
        for(int i=0;i<n;++i){out[i]+=alpha*p[i];r[i]-=alpha*ap[i];residual+=r[i]*r[i];}
        *iterations=iteration+1;
        if(residual<=bound)return 0;
        double next=0;for(int i=0;i<n;++i){z[i]=r[i]/diag[i];next+=r[i]*z[i];}
        double beta=next/rz;for(int i=0;i<n;++i)p[i]=z[i]+beta*p[i];rz=next;
    }
    return 1;
}
