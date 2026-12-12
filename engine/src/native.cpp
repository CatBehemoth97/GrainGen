// Voronoi Partitioner native kernels (MIT); Voro++ retains its bundled BSD license.
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <vector>
#include "voro++.hh"

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
using Point = std::vector<double>;
using Polygon = std::vector<Point>;
using Geometry = std::vector<Polygon>;

static double distance2(const Point &a, const Point &b) {
    double s=0; for(size_t k=0;k<a.size();++k) s+=(a[k]-b[k])*(a[k]-b[k]); return s;
}
static Polygon clip(const Polygon &p, double nx, double ny, double b, double tol) {
    if(p.empty()) return {};
    bool any_inside=false,any_outside=false;
    for(const auto &a:p) {bool inside=nx*a[0]+ny*a[1]-b<=0;any_inside|=inside;any_outside|=!inside;}
    if(!any_outside) return p;
    if(!any_inside) return {};
    Polygon result;
    for(size_t k=0;k<p.size();++k) {
        const auto &a=p[k], &c=p[(k+1)%p.size()];
        double da=nx*a[0]+ny*a[1]-b, dc=nx*c[0]+ny*c[1]-b;
        if(da<=0) result.push_back(a);
        if((da<=0)!=(dc<=0)) {
            double t=da/(da-dc); result.push_back({a[0]+t*(c[0]-a[0]),a[1]+t*(c[1]-a[1])});
        }
    }
    Polygon cleaned;
    for(const auto &v:result) if(cleaned.empty() || distance2(v,cleaned.back())>tol*tol) cleaned.push_back(v);
    if(cleaned.size()>1 && distance2(cleaned.front(),cleaned.back())<=tol*tol) cleaned.pop_back();
    if(cleaned.size()<3) cleaned.clear();
    double twice_area=0;
    for(size_t k=0;k<cleaned.size();++k) {
        const auto &a=cleaned[k],&b=cleaned[(k+1)%cleaned.size()];twice_area+=a[0]*b[1]-b[0]*a[1];
    }
    if(std::abs(twice_area)<=2*tol*tol) cleaned.clear();
    return cleaned;
}
API void vp_free(void *p) {std::free(p);}
API const char *vp_version() {return "vp-native-3/voro++-0.4.6";}

// In-process ABI uses a packed double buffer, avoiding expensive float-to-text
// conversion on every optimization evaluation. Only external job files use JSON.
// [length, (face_count, neighbor_count, volume, surface, neighbors,
//           (vertex_count, coordinates...)...)...]
// Ownership passes to caller, then vp_free.
API int vp_compute(int dim, int count, const double *lo, const double *hi,
    const double *sites, const double *weights, int piece_count, const int *sizes,
    const double *polygon_vertices, double tolerance, void **output) {
    *output=nullptr;
    try {
        if(count<1 || (dim!=2 && dim!=3)) return 1;
        std::vector<Geometry> cells(count);
        std::vector<std::vector<int>> neighbors(count);
        std::vector<double> volumes(count),surfaces(count);
        if(dim==2) {
            Geometry pieces; int offset=0;
            for(int f=0;f<piece_count;++f) {
                Polygon p;
                for(int v=0;v<sizes[f];++v) {p.push_back({polygon_vertices[2*offset],polygon_vertices[2*offset+1]});++offset;}
                pieces.push_back(p);
            }
            for(int i=0;i<count;++i) {
                Geometry g=pieces;
                for(int j=0;j<count && !g.empty();++j) if(i!=j) {
                    double px=sites[2*i],py=sites[2*i+1],qx=sites[2*j],qy=sites[2*j+1];
                    double nx=2*(qx-px),ny=2*(qy-py);
                    double b=qx*qx-px*px+qy*qy-py*py+weights[i]-weights[j];
                    Geometry next;
                    for(const auto &p:g) {auto q=clip(p,nx,ny,b,tolerance);if(!q.empty()) next.push_back(q);}
                    g=std::move(next);
                }
                cells[i]=std::move(g);
                for(int j=0;j<count;++j) if(i!=j) {
                    double px=sites[2*i],py=sites[2*i+1],qx=sites[2*j],qy=sites[2*j+1];
                    double nx=2*(qx-px),ny=2*(qy-py),b=qx*qx-px*px+qy*qy-py*py+weights[i]-weights[j];
                    double eps=tolerance*std::max(2*std::hypot(qx-px,qy-py),tolerance)*5;
                    bool matched=false;
                    for(const auto &p:cells[i]) for(size_t k=0;k<p.size();++k) {
                        const auto &a=p[k],&c=p[(k+1)%p.size()];
                        if(std::abs(nx*a[0]+ny*a[1]-b)<=eps && std::abs(nx*c[0]+ny*c[1]-b)<=eps) matched=true;
                    }
                    if(matched) neighbors[i].push_back(j);
                }
            }
        } else {
            double scale=0;for(int k=0;k<3;++k) scale+=(hi[k]-lo[k])*(hi[k]-lo[k]);scale=std::sqrt(scale);
            double low_weight=*std::min_element(weights,weights+count);
            int blocks=std::max(1,int(std::cbrt(double(count)/5.0)));
            // container storage is half-open at its upper bounds, whereas our
            // domain is closed. Enlarge storage only for exact boundary sites,
            // then clip back with exact walls without moving any generator.
            bool boundary=false;
            for(int i=0;i<count;++i) for(int k=0;k<3;++k) if(sites[3*i+k]==hi[k]) boundary=true;
            double margin=boundary?1e-7:0;
            double widths[3]={(hi[0]-lo[0])/scale,(hi[1]-lo[1])/scale,(hi[2]-lo[2])/scale};
            voro::container_poly container(0,widths[0]+margin,0,widths[1]+margin,
                0,widths[2]+margin,blocks,blocks,blocks,false,false,false,8);
            voro::wall_plane upper_x(1,0,0,widths[0]),upper_y(0,1,0,widths[1]),upper_z(0,0,1,widths[2]);
            if(boundary) {container.add_wall(upper_x);container.add_wall(upper_y);container.add_wall(upper_z);}
            for(int i=0;i<count;++i) container.put(i,(sites[3*i]-lo[0])/scale,
                (sites[3*i+1]-lo[1])/scale,(sites[3*i+2]-lo[2])/scale,
                std::sqrt(std::max(0.0,weights[i]-low_weight))/scale);
            voro::c_loop_all loop(container);voro::voronoicell_neighbor cell;
            if(loop.start()) do {
                int id=loop.pid();
                if(container.compute_cell(cell,loop)) {
                    std::vector<double> vertices;std::vector<int> faces;
                    cell.vertices((sites[3*id]-lo[0])/scale,(sites[3*id+1]-lo[1])/scale,
                        (sites[3*id+2]-lo[2])/scale,vertices);
                    cell.face_vertices(faces);
                    cell.neighbors(neighbors[id]);
                    volumes[id]=cell.volume()*scale*scale*scale;
                    surfaces[id]=cell.surface_area()*scale*scale;
                    for(size_t f=0;f<faces.size();) {
                        int n=faces[f++];Polygon p;
                        for(int v=0;v<n;++v) {
                            int index=faces[f++];Point point(3);
                            for(int k=0;k<3;++k) point[k]=vertices[3*index+k]*scale+lo[k];
                            p.push_back(point);
                        }
                        cells[id].push_back(p);
                    }
                }
            } while(loop.inc());
        }
        std::vector<double> packed(1);
        for(int i=0;i<count;++i) {
            size_t n=0;for(int j:neighbors[i]) if(j>=0) ++n;
            packed.push_back(cells[i].size());packed.push_back(n);
            packed.push_back(volumes[i]);packed.push_back(surfaces[i]);
            for(int j:neighbors[i]) if(j>=0) packed.push_back(j);
            for(const auto &face:cells[i]) {
                packed.push_back(face.size());
                for(const auto &v:face) for(double x:v) packed.push_back(x);
            }
        }
        packed[0]=packed.size();*output=std::malloc(packed.size()*sizeof(double));
        if(!*output) return 2;
        std::memcpy(*output,packed.data(),packed.size()*sizeof(double));return 0;
    } catch(...) {return 3;}
}

API int vp_solve(int n, const double *matrix, const double *rhs, double *out) {
    try {
        std::vector<double> a(n*(n+1));
        for(int i=0;i<n;++i) {for(int j=0;j<n;++j) a[i*(n+1)+j]=matrix[i*n+j];a[i*(n+1)+n]=rhs[i];}
        for(int k=0;k<n;++k) {
            int pivot=k;
            for(int i=k+1;i<n;++i) if(std::abs(a[i*(n+1)+k])>std::abs(a[pivot*(n+1)+k])) pivot=i;
            if(std::abs(a[pivot*(n+1)+k])<1e-20) return 1;
            for(int j=k;j<=n;++j) std::swap(a[k*(n+1)+j],a[pivot*(n+1)+j]);
            for(int i=k+1;i<n;++i) {
                double r=a[i*(n+1)+k]/a[k*(n+1)+k];
                for(int j=k+1;j<=n;++j) a[i*(n+1)+j]-=r*a[k*(n+1)+j];
            }
        }
        for(int i=n-1;i>=0;--i) {
            double v=a[i*(n+1)+n];for(int j=i+1;j<n;++j) v-=a[i*(n+1)+j]*out[j];out[i]=v/a[i*(n+1)+i];
        }
        return 0;
    } catch(...) {return 2;}
}
