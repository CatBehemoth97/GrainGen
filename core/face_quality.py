"""Independent size and shape checks for grain interfaces."""
import math

from core.geometry3d import cross, dot, sub, unit


RELATIVE = 'Relative to mesh size'
ABSOLUTE = 'Model units'


def thresholds(units=RELATIVE, mesh_size=1.0, minimum_area=0.05,
               minimum_width=0.25, maximum_aspect=10.0):
    if units not in (RELATIVE, ABSOLUTE):
        raise ValueError('Choose Face Quality threshold units')
    if any(not math.isfinite(value) or value < 0 for value in (minimum_area, minimum_width, maximum_aspect)):
        raise ValueError('Face Quality limits must be finite and nonnegative')
    if maximum_aspect and maximum_aspect < 1:
        raise ValueError('Maximum aspect ratio must be at least 1, or 0 to disable')
    scale = mesh_size if units == RELATIVE else 1.0
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('Face Quality reference element size must be finite and positive')
    area = minimum_area * scale * scale
    width = minimum_width * scale
    if not math.isfinite(area) or not math.isfinite(width):
        raise ValueError('Face Quality limits are too large in model units')
    if not any((area, width, maximum_aspect)):
        raise ValueError('Enable at least one Face Quality limit')
    return {'minimum_area': area, 'minimum_width': width, 'maximum_aspect': maximum_aspect,
            'reference_mesh_size': mesh_size if units == RELATIVE else None, 'units': units}


def _hull(points):
    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    def chain(ordered):
        side = []
        for point in ordered:
            while len(side) >= 2 and turn(side[-2], side[-1], point) <= 0:
                side.pop()
            side.append(point)
        return side[:-1]

    points = sorted(set(points))
    return chain(points) + chain(reversed(points))


def planar_dimensions(points, normal):
    """Minimum parallel-strip width and span perpendicular to that width.

    The convex hull is necessary for unordered CAD vertices and sampled arcs.
    Internal holes and local necks in concave profiles do not affect this metric.
    """
    if len(points) < 3:
        return None, None
    normal = unit(normal)
    axis = min(((1, 0, 0), (0, 1, 0), (0, 0, 1)), key=lambda a: abs(dot(a, normal)))
    u = unit(cross(normal, axis))
    v = cross(normal, u)
    vectors = [sub(point, points[0]) for point in points]
    hull = _hull([(dot(p, u), dot(p, v)) for p in vectors])
    if len(hull) < 3:
        return None, None

    strips = []
    for a, b in zip(hull, hull[1:] + hull[:1]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        norm = math.hypot(dx, dy)
        along = [(x*dx+y*dy)/norm for x, y in hull]
        across = [(y*dx-x*dy)/norm for x, y in hull]
        strips.append((max(across)-min(across), max(along)-min(along)))
    width = min(w for w, _ in strips)
    if width <= 0:
        return None, None
    span = min(length for w, length in strips if w <= width*(1+1e-10))
    return width, max(1.0, span / width)


def flags(area, width, aspect, limits):
    """Return exceeded limits and a score for triage, with width listed first."""
    tests = (
        ('narrow', width, limits['minimum_width'], False),
        ('small_area', area, limits['minimum_area'], False),
        ('elongated', aspect, limits['maximum_aspect'], True),
    )
    reasons = []
    severity = 1.0
    for reason, value, limit, is_max in tests:
        if not limit or value is None:
            continue
        if (value > limit if is_max else value < limit):
            reasons.append(reason)
            factor = value / limit if is_max else limit / max(value, 1e-300)
            severity = max(severity, min(factor, 1e12))
    return reasons, severity


def quality_limit(dimension, measure, count, percent):
    if not 0 <= percent <= 100:
        raise ValueError('Face Quality must be between 0 and 100 percent')
    length = (measure / count) ** (1.0 / dimension)
    return percent * 0.01 * length ** (dimension - 1)


def _small_entities(domain, cells, limit):
    from core.topology3d import face_area
    # Match the two owners of a shared facet by its vertices.
    small = {}
    for i, cell in enumerate(cells):
        entities = cell['geometry'] if domain.dimension == 3 else cell['edges']
        for entity in entities:
            size = face_area(entity) if domain.dimension == 3 else math.dist(*entity)
            if size >= limit:
                continue
            key = tuple(sorted(tuple(round(x/domain.tol) for x in p) for p in entity))
            if key not in small:
                center = tuple(sum(axis)/len(entity) for axis in zip(*entity))
                small[key] = (size, center, [])
            small[key][2].append(i)
    return list(small.values())


def improve(domain, cells, targets, shape, percent, tolerance, shape_tolerance,
            calculator, linear_solver, sparse_solver, progress, passes=12):
    """Move sites next to undersized facets and refit the original volume targets."""
    from core.optimization import fit_weights, size_error
    dim = domain.dimension
    limit = quality_limit(dim, domain.measure, len(cells), percent)
    small = _small_entities(domain, cells, limit)
    report = {'percent': percent, 'limit': limit, 'before': len(small),
              'metric': 'face_area' if dim == 3 else 'edge_length', 'accepted': 0}
    size_bound = max(size_error(cells, targets), tolerance**2)
    metric = 'sphericity' if dim == 3 else 'circularity'

    def shape_error(grains):
        if not shape:
            return 0.0
        return math.sqrt(sum((c[metric]-t)**2 for c,t in zip(grains,shape))/len(grains))

    def score(facets):
        # Penalize near-zero facets more heavily than borderline ones.
        return sum(1.0 + (1.0-value/limit)**2 for value,_,_ in facets)

    shape_bound = max(shape_tolerance, shape_error(cells) + 0.002)
    for step in range(passes):
        if not small:
            break
        if progress:
            progress('face_quality', step+1, passes, '%d below target' % len(small))
        sites = [c['seed'] for c in cells]
        weights = [c['weight'] for c in cells]
        moved = set()
        # Moving both sites away can eliminate a tiny contact. Moving them
        # toward it can widen it. Test both directions at shrinking distances.
        rate = (1, -1, 0.45, -0.45)[step % 4] * 0.65**(step//4)
        candidates = sorted(small)
        sweep = 0
        if step >= 12:
            # When a simultaneous update stalls, adjust one neighborhood at a time.
            idx = ((step-12)//2) % len(candidates)
            sweep = (step-12)//(2*len(candidates))
            amplitude = (0.65, 0.3, 0.12, 0.9)[sweep % 4]
            candidates = [candidates[idx]]
            rate = (1 if step%2 == 0 else -1) * amplitude
        for value, center, owners in candidates:
            for i in owners:
                if i in moved or (sweep >= 2 and i != owners[(sweep//2) % len(owners)]):
                    continue
                point = sites[i]
                length = math.dist(center, point)
                if length <= domain.tol:
                    continue
                shift = min(0.08*targets[i]**(1.0/dim), 0.45*limit**(1.0/(dim-1)))
                trial = tuple(x + rate*shift*(y-x)/length for x,y in zip(point,center))
                if domain.contains(trial):
                    sites[i] = trial
                    moved.add(i)
        if not moved:
            continue
        try:
            candidate, _, _ = fit_weights(domain, sites, targets, weights, tolerance,
                max_iterations=5, calculator=calculator, linear_solver=linear_solver,
                sparse_solver=sparse_solver)
        except ValueError:
            continue
        if any(c['measure'] <= domain.measure*1e-14 for c in candidate):
            continue
        if size_error(candidate, targets) > size_bound or shape_error(candidate) > shape_bound:
            continue
        residual = _small_entities(domain, candidate, limit)
        if len(residual) <= len(small) and score(residual) < score(small):
            cells, small = candidate, residual
            report['accepted'] += 1
    report['after'] = len(small)
    return cells, report
