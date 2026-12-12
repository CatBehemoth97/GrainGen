"""Geometry measurements shared by regularization, CAE inspection and reports."""
import math
from core.face_quality import planar_dimensions
from core.geometry3d import cross, sub, dot
from core.topology3d import face_area


DEFAULTS = dict(mode='Relative', edge=10., area=1., width=5., aspect=10.,
                volume=2., flatness=5., passes=3, repair=True)


def settings(options, dimension):
    if not isinstance(options, dict) or set(options)-set(DEFAULTS):
        raise ValueError('Unknown regularization settings')
    cfg = dict(DEFAULTS, **options)
    if cfg['mode'] not in ('Relative', 'Absolute') or not isinstance(cfg['repair'], bool):
        raise ValueError('Check regularization units and repair option')
    for key in ('edge','area','width','aspect','volume','flatness','passes'):
        if type(cfg[key]) not in (float,int) or not 0 <= cfg[key] < math.inf:
            raise ValueError('Enter a nonnegative finite value for '+key)
    if not 1 <= cfg['passes'] <= 10 or int(cfg['passes']) != cfg['passes']:
        raise ValueError('Choose 1 to 10 regularization passes')
    cfg['passes'] = int(cfg['passes'])
    if cfg['volume'] > 100 or cfg['flatness'] > 90:
        raise ValueError('Check area or volume change (0-100%) and flatness (0-90 degrees)')
    if dimension == 2:
        cfg.update(area=0., width=0., aspect=0.)
    if 0 < cfg['aspect'] < 1:
        raise ValueError('Aspect ratio must be at least one, or zero to disable')
    if not any(cfg[k] for k in ('edge','area','width','aspect')):
        raise ValueError('Enable at least one regularization criterion')
    return cfg


def limits(cfg, dimension, measure, count):
    length = (measure/count)**(1./dimension)
    relative = cfg['mode']=='Relative'
    return dict(edge=cfg['edge']*(length/100 if relative else 1),
                area=cfg['area']*(length**2/100 if relative else 1),
                width=cfg['width']*(length/100 if relative else 1),
                aspect=cfg['aspect'])


def statistics(lengths, faces):
    return dict(min_edge=min(lengths,default=None),
                min_area=min((a for a,w,r in faces),default=None),
                min_width=min((w for a,w,r in faces if w is not None),default=None),
                max_aspect=max((r for a,w,r in faces if r is not None),default=None),
                unmeasured=sum(w is None for a,w,r in faces))


def counts(lengths, faces, lim):
    return dict(short_edges=sum(l < lim['edge'] for l in lengths),
                small_faces=sum(a < lim['area'] for a,w,r in faces),
                narrow_faces=sum(w is not None and w < lim['width'] for a,w,r in faces),
                elongated_faces=sum(r is not None and r > lim['aspect'] > 0 for a,w,r in faces))


def face_ratios(area,width,aspect,lim):
    if lim['area']:
        yield math.sqrt(area/lim['area'])
    if lim['width'] and width is not None:
        yield width/lim['width']
    if lim['aspect'] and aspect:
        yield lim['aspect']/aspect


def dimensions(poly):
    # The input is a cyclic convex polygon. Use the strongest triangle normal.
    offsets = [sub(p,poly[0]) for p in poly[1:]]
    normals = [cross(a,b) for a,b in zip(offsets,offsets[1:])]
    normal = max(normals,key=lambda n:dot(n,n))
    if not dot(normal,normal):
        raise ValueError('Degenerate grain face')
    return (face_area(poly),) + planar_dimensions(poly,normal)


class Geometry:
    """Unique edges, incident grains and planar facets of a power diagram."""
    def __init__(self, domain, cells, lim):
        self.vertices = {}
        self.owners = {}
        self.edges = {}
        self.bad = []
        self.short = []
        self.score = 0.
        facets = {}
        faces = []
        tolerance = domain.tol*5
        for i,cell in enumerate(cells):
            pieces = cell['geometry'] if domain.dimension==3 else cell['edges']
            for poly in pieces:
                ids = []
                for p in poly:
                    key = tuple(round(x/tolerance) for x in p)
                    ids.append(key)
                    self.vertices[key] = p
                    self.owners.setdefault(key,set()).add(i)
                if domain.dimension==3:
                    fkey = tuple(sorted(ids))
                    if fkey in facets:
                        facets[fkey].append(i)
                        continue
                    grains = facets[fkey] = [i]
                    metrics = dimensions(poly)
                    faces.append(metrics)
                    ratios = list(face_ratios(*metrics,lim))
                    if ratios and min(ratios)<1:
                        center = tuple(sum(axis)/len(poly) for axis in zip(*poly))
                        self.bad.append((min(ratios),center,grains))
                        self.score += sum(self.penalty(r) for r in ratios if r<1)
                for a,b in zip(ids,ids[1:]+ids[:1]):
                    if a==b:
                        raise ValueError('Edge below topology tolerance')
                    if a>b:
                        a,b=b,a
                    self.edges[a,b] = math.dist(self.vertices[a],self.vertices[b])
        self.stats = statistics(self.edges.values(),faces)
        self.stats.update(counts(self.edges.values(),faces,lim))
        self.stats['grains'] = len(cells)
        metric = 'sphericity' if domain.dimension==3 else 'circularity'
        self.stats['mean_shape'] = sum(c[metric] for c in cells)/len(cells)
        for (a,b),length in self.edges.items():
            if length < lim['edge']:
                ratio = length/lim['edge']
                center = tuple((x+y)/2 for x,y in zip(self.vertices[a],self.vertices[b]))
                self.bad.append((ratio,center,sorted(self.owners[a]|self.owners[b])))
                self.short.append((length,a,b))
                self.score += self.penalty(ratio)
        self.bad.sort()
        self.short.sort()

    @staticmethod
    def penalty(ratio):
        return 1. - math.log(max(ratio,1.e-12))

    def better_than(self, old, lim):
        if self.score >= old.score-1.e-9:
            return False
        if any(self.stats[k]>old.stats[k] for k in ('short_edges','small_faces')):
            return False
        # Fewer defects cannot compensate for a new microscopic edge.
        for key,threshold in (('min_edge','edge'),('min_area','area'),('min_width','width')):
            if old.stats[key] is not None and lim[threshold]:
                if self.stats[key] < min(old.stats[key],lim[threshold])*(1-1.e-7):
                    return False
        if lim['aspect'] and self.stats['max_aspect'] > max(old.stats['max_aspect'],lim['aspect'])*(1+1.e-7):
            return False
        return True
