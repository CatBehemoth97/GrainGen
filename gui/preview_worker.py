"""Isolated preview process. The CAE GUI polls it without blocking."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gui.structure_drawing import render


def main():
    with open('request.json', encoding='utf-8') as stream:
        request = json.load(stream)
    try:
        png, info = render(**request)
        with open('preview.png', 'wb') as stream:
            stream.write(png)
    except Exception as error:
        info = {'error': str(error)}
    with open('result.json', 'w', encoding='utf-8') as stream:
        json.dump(info, stream)


if __name__ == '__main__':
    main()
