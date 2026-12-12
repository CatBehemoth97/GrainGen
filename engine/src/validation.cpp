// Independent full power-inequality and reciprocal-interface checks (MIT).
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <vector>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
using P=std::vector<double>;
using Face=std::vector<P>;
using Cell=std::vector<Face>;
static double dist2(const P&a,const P&b) {double s=0;for(size_t k=0;k<a.size();++k)s+=(a[k]-b[k])*(a[k]-b[k]);return s;}

API int vp_sites_check(int dim,int n,const double*sites,double tol) {
    for(int i=0;i<n;++i)for(int j=0;j<i;++j) {
        double d2=0;for(int k=0;k<dim;++k){double d=sites[i*dim+k]-sites[j*dim+k];d2+=d*d;}
        if(d2<=tol*tol)return 1;
    }
    return 0;
}

API int vp_power_check(int dim,int n,const double*sites,const double*weights,
    int vertex_count,const int*owners,const double*points,double epsilon) {
    int violations=0;
    for(int v=0;v<vertex_count;++v) {
        int owner=owners[v];if(owner<0||owner>=n)return -1;
        const double *p=points+v*dim;double own=-weights[owner];
        for(int k=0;k<dim;++k) {double d=p[k]-sites[owner*dim+k];own+=d*d;}
        for(int j=0;j<n;++j) {
            double other=-weights[j];for(int k=0;k<dim;++k) {double d=p[k]-sites[j*dim+k];other+=d*d;}
            if(own>other+epsilon) {++violations;break;}
        }
    }
    return violations;
}

// packed geometry has per-cell [piece_count,(vertex_count,coordinates...)...].
// In 2D pieces are the already seam-cancelled boundary edges.
API int vp_interfaces_check(int dim,int n,const double*sites,const double*weights,
    const double*measures,const double*packed,double tol,void**output) {
    *output=nullptr;
    try {
        std::vector<Cell>cells(n);size_t offset=0;
        for(int i=0;i<n;++i) {
            int nf=int(packed[offset++]);
            for(int f=0;f<nf;++f) {
                int nv=int(packed[offset++]);Face face;
                for(int v=0;v<nv;++v) {P p(dim);for(int k=0;k<dim;++k)p[k]=packed[offset++];face.push_back(p);}
                cells[i].push_back(face);
            }
        }
        int errors=0;std::vector<double>pairs;
        for(int i=0;i<n;++i)for(int j=i+1;j<n;++j) {
            P normal(dim);double b=weights[i]-weights[j],d2=0;
            for(int k=0;k<dim;++k) {double p=sites[i*dim+k],q=sites[j*dim+k];normal[k]=2*(q-p);b+=q*q-p*p;d2+=(p-q)*(p-q);}
            double eps=tol*std::max(2*std::sqrt(d2),tol)*5;
            if(measures[j]<=std::pow(tol,dim))continue;
            bool adjacent=false;
            for(const auto&face:cells[i]) {
                bool on=true;
                for(const auto&p:face) {double dot=0;for(int k=0;k<dim;++k)dot+=normal[k]*p[k];if(std::abs(dot-b)>eps){on=false;break;}}
                if(!on)continue;
                adjacent=true;
                if(dim==3) {
                    bool matched=false;
                    for(const auto&other:cells[j]) {
                        bool all=true;
                        for(const auto&p:face) {bool found=false;for(const auto&q:other)if(dist2(p,q)<=tol*tol*400){found=true;break;}if(!found){all=false;break;}}
                        if(all){matched=true;break;}
                    }
                    if(!matched)++errors;
                } else {
                    const auto&a=face[0];const auto&b=face[1];double length=std::sqrt(dist2(a,b)),matched=0;
                    for(const auto&edge:cells[j]) {
                        const auto&u=edge[0];const auto&v=edge[1];
                        double cu=(b[0]-a[0])*(u[1]-a[1])-(b[1]-a[1])*(u[0]-a[0]);
                        double cv=(b[0]-a[0])*(v[1]-a[1])-(b[1]-a[1])*(v[0]-a[0]);
                        if(std::abs(cu)<=tol*length*10&&std::abs(cv)<=tol*length*10) {
                            double t1=0,t2=0;for(int k=0;k<2;++k){t1+=(u[k]-a[k])*(b[k]-a[k]);t2+=(v[k]-a[k])*(b[k]-a[k]);}
                            t1/=length*length;t2/=length*length;
                            matched+=std::max(0.,std::min(1.,std::max(t1,t2))-std::max(0.,std::min(t1,t2)))*length;
                        }
                    }
                    if(std::abs(matched-length)>tol*50)++errors;
                }
            }
            if(adjacent) {pairs.push_back(i);pairs.push_back(j);}
        }
        std::vector<double>result={double(pairs.size()+2),double(errors)};result.insert(result.end(),pairs.begin(),pairs.end());
        *output=std::malloc(result.size()*sizeof(double));if(!*output)return 2;
        std::memcpy(*output,result.data(),result.size()*sizeof(double));return 0;
    }catch(...){return 1;}
}
