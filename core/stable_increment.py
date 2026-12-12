"""Read the initial element estimates in an Abaqus/Explicit data check."""
import math
import re


def parse_status(text):
    section = text.upper().partition('STABLE TIME INCREMENT INFORMATION')[2]
    section = section.partition('SOLUTION PROGRESS')[0]
    match = re.search(r'INITIAL TIME INCREMENT\s*=\s*(\S+)', section)
    if not match:
        raise ValueError('No initial stable time increment in the Explicit status file.')

    def number(token):
        value = float(token.replace('D', 'E'))
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Invalid stable time increment in the Explicit status file.')
        return value

    critical = []
    table = section.partition('MOST CRITICAL ELEMENTS')[2]
    for line in table.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[0].isdigit() and fields[1].isdigit():
            critical.append({'label': int(fields[0]), 'rank': int(fields[1]),
                             'increment': number(fields[2])})
    return {'status': 'available', 'initial': number(match.group(1)),
            'units': 'model time units', 'method': 'Abaqus/Explicit Data Check',
            'scope': 'isolated mesh Part, initial state, no mass scaling or contacts',
            'critical_elements': sorted(critical, key=lambda e: e['rank'])}


def format_increment(report):
    info = report['stable_time_increment']
    lines = [report['result_part'], '',
             'Solid elements    %d' % report['solid_elements'],
             'Cohesive elements    %d' % report['cohesive_elements'], '']
    if info['status'] == 'available':
        lines += ['Abaqus/Explicit  |  Initial stable time increment',
                  '%.6e model time units' % info['initial'], '']
        if info['critical_elements']:
            lines.append('Critical elements    ID / type / time increment')
            for item in info['critical_elements'][:5]:
                lines.append('    %d    %s    %.6e' % (item['label'], item['type'], item['increment']))
        lines += ['', 'Data Check covers this Part alone, without mass scaling or contact.',
                  'A smaller increment usually requires more steps in time.',
                  'The stable increment can change during the analysis.']
    elif info['status'] == 'disabled':
        lines.append('Abaqus/Explicit Data Check was disabled.')
    else:
        lines += ['Stable time increment unavailable.', info['reason'],
                  'Run Explicit Data Check on the assembled model after setup.']
    return '\n'.join(lines)
