"""Measure actual shared faces on a solid Abaqus Part and review the findings."""
import csv
import math
import os
import tempfile

from core.face_quality import flags, planar_dimensions
from core.geometry3d import cross, dot, sub
from core.topology3d import face_area


def _boundary_points(part, face, tolerance, edge_cache):
    points = [part.vertices[i].pointOn[0] for i in face.getVertices()]
    sampled = False
    for index in face.getEdges():
        if index not in edge_cache:
            edge = part.edges[index]
            ends = [part.vertices[i].pointOn[0] for i in edge.getVertices()]
            # CAE returns rounded edge lengths even for exact lines. Check
            # the chord with a relative tolerance before querying curvature.
            length = edge.getSize(printResults=False)
            straight = len(ends) == 2 and abs(length-math.dist(*ends)) <= max(tolerance,length*1.e-6)
            edge_cache[index] = [] if straight else [
                edge.getCurvature(parameter=i/32.0)['evaluationPoint'] for i in range(1, 32)
            ] + [edge.pointOn[0]]
        samples = edge_cache[index]
        points.extend(samples)
        sampled |= bool(samples)
    return points, sampled


def _covering_face(grains, names, tolerance, limits):
    a, b = (grains[name] for name in names)
    direction = sub(b['seed'], a['seed'])
    distance = math.sqrt(dot(direction, direction))
    if not distance:
        return None
    normal = tuple(x/distance for x in direction)
    offset = (distance**2 + a['weight'] - b['weight']) / (2*distance)
    for polygon in a['covering_geometry']:
        if all(abs(dot(sub(point, a['seed']), normal) - offset) <= tolerance for point in polygon):
            area = face_area(polygon)
            width, aspect = planar_dimensions(polygon, normal)
            reasons, _ = flags(area, width, aspect, limits)
            return {'area': area, 'width': width, 'aspect': aspect, 'reasons': reasons}
    return None


def scan(part, limits, grains=None, covering_tolerance=None, progress=None):
    from abaqusConstants import THREE_D

    if part.space != THREE_D or not len(part.cells):
        raise ValueError('Face Quality requires a 3D Part with solid geometry')
    covering_grains = {}
    if grains is not None:
        owners = {}
        for grain in grains:
            name = 'Grain_%04d' % grain['id']
            owners.update({index: name for index in grain['native_cell_indices']})
            if grain.get('covering_geometry'):
                covering_grains[name] = grain
    else:
        owners = {}
        for name in part.sets.keys():
            if name.startswith('Grain_') and name[6:].isdigit():
                for cell in part.sets[name].cells or ():
                    owners.setdefault(cell.index, set()).add(name)
        owners = {index: next(iter(names)) for index, names in owners.items() if len(names) == 1}

    bounds = part.cells.getBoundingBox()
    tolerance = max(math.dist(bounds['low'], bounds['high'])*1e-8, 1e-12)
    width_requested = bool(limits['minimum_width'] or limits['maximum_aspect'])
    edge_cache = {}
    covering_faces = {}
    report = {'part': part.name, 'face_scope': 'shared faces between solid cells', 'thresholds': limits,
              'examined_faces': 0, 'unmeasured_shape_faces': 0, 'measurement_errors': [], 'faces': []}
    for number, face in enumerate(part.faces, 1):
        if progress:
            progress('face_quality', number, len(part.faces), 'Checking small and narrow internal faces')
        cells = tuple(sorted(face.getCells()))
        if len(cells) != 2 or (cells[0] in owners and owners[cells[0]] == owners.get(cells[1])):
            continue

        report['examined_faces'] += 1
        names = [owners.get(index, 'Cell index %d' % index) for index in cells]
        area = part.getArea(faces=part.faces[face.index:face.index+1], relativeAccuracy=1e-8)
        width = aspect = None
        method = 'unavailable'
        try:
            point = face.pointOn[0]
            normal = face.getNormal(point=point)
            curvature = face.getCurvature(point=point)
            points, sampled = _boundary_points(part, face, tolerance, edge_cache)
            span = max((math.dist(point, p) for p in points), default=0.0)
            curved = max(abs(curvature['curvature1']), abs(curvature['curvature2'])) * span > 1e-5
            if not curved and all(abs(dot(sub(p, point), normal)) <= tolerance for p in points):
                width, aspect = planar_dimensions(points, normal)
                if width is not None:
                    method = 'sampled_boundary' if sampled else 'planar_vertices'
        except Exception as error:
            report['measurement_errors'].append({'face_index': face.index, 'message': str(error)})

        if width is None:
            report['unmeasured_shape_faces'] += 1
        reasons, severity = flags(area, width, aspect, limits)
        if not reasons and (width is not None or not width_requested):
            continue

        row = {'face_index': face.index, 'cell_indices': cells, 'grain_a': names[0], 'grain_b': names[1],
               'area': area, 'width': width, 'aspect': aspect, 'width_method': method,
               'reasons': reasons, 'severity': severity}
        if covering_tolerance is not None and all(name in covering_grains for name in names):
            pair = tuple(sorted(names))
            if pair not in covering_faces:
                covering_faces[pair] = _covering_face(covering_grains, pair, covering_tolerance, limits)
            baseline = covering_faces[pair]
            if baseline is not None:
                row['covering_face'] = baseline
                row['new_flags_since_covering'] = [reason for reason in reasons if reason not in baseline['reasons']]
        report['faces'].append(row)

    report['faces'].sort(key=lambda row: (not bool(row['reasons']), -row['severity'], row['face_index']))
    report['flagged_faces'] = sum(bool(row['reasons']) for row in report['faces'])
    return report


def write_report(report, prefix):
    if prefix:
        path = os.path.abspath(os.path.expanduser(prefix)) + '_face_quality.csv'
    else:
        folder = tempfile.mkdtemp(prefix='voronoi_face_quality_')
        path = os.path.join(folder, 'face_quality.csv')
    columns = ('face_index', 'grain_a', 'grain_b', 'area', 'width', 'aspect', 'width_method', 'reasons',
               'covering_area', 'covering_width', 'covering_aspect', 'covering_reasons', 'new_flags_since_covering')
    with open(path, 'w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction='ignore')
        writer.writeheader()
        for row in report['faces']:
            record = dict(row, reasons='; '.join(row['reasons']))
            original = row.get('covering_face')
            if original is not None:
                for key in ('area', 'width', 'aspect'):
                    record['covering_' + key] = original[key]
                record['covering_reasons'] = '; '.join(original['reasons'])
                record['new_flags_since_covering'] = '; '.join(row['new_flags_since_covering'])
            writer.writerow(record)
    report['csv'] = path


def show_report(session, part, report):
    print('Face Quality: %d flagged / %d internal faces; shape unavailable for %d.' % (
        report['flagged_faces'], report['examined_faces'], report['unmeasured_shape_faces']))
    print('Face Quality CSV: ' + report['csv'])
    for row in report['faces'][:10]:
        width = 'n/a' if row['width'] is None else '%.4g' % row['width']
        aspect = 'n/a' if row['aspect'] is None else '%.3g' % row['aspect']
        print('Face %d | %s / %s | area %.4g | width %s | ratio %s | %s' % (
            row['face_index'], row['grain_a'], row['grain_b'], row['area'], width, aspect,
            ', '.join(row['reasons']) or 'shape unavailable'))
    if not session.attachedToGui:
        return

    # A separate viewport exposes internal faces without hiding the Part in the main view.
    from abaqusConstants import DEFAULT_MODEL, OFF
    from abaqus import highlight
    import displayGroupMdbToolset as display

    indices = sorted(row['face_index'] for row in report['faces'] if row['reasons'])
    name = 'Voronoi Face Quality'
    if indices or name in session.viewports:
        viewport = session.viewports[name] if name in session.viewports else session.Viewport(name=name)
        viewport.setValues(displayedObject=part)
        viewport.partDisplay.setValues(mesh=OFF)
        if indices:
            viewport.partDisplay.displayGroup.replace(leaf=display.LeafFromGeometry(faceSeq=tuple(part.faces[i] for i in indices)))
            viewport.makeCurrent()
            viewport.view.fitView()
            for index in indices[:10]:
                highlight(part.faces[index])
        else:
            viewport.partDisplay.displayGroup.replace(leaf=display.Leaf(DEFAULT_MODEL))
