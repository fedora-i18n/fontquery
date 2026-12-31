# diff.py
# Copyright (C) 2023-2024 Red Hat, Inc.
#
# Authors:
#   Akira TAGOH  <tagoh@redhat.com>
#
# Permission is hereby granted, without written agreement and without
# license or royalty fees, to use, copy, modify, and distribute this
# software and its documentation for any purpose, provided that the
# above copyright notice and the following two paragraphs appear in
# all copies of this software.
#
# IN NO EVENT SHALL THE COPYRIGHT HOLDER BE LIABLE TO ANY PARTY FOR
# DIRECT, INDIRECT, SPECIAL, INCIDENTAL, OR CONSEQUENTIAL DAMAGES
# ARISING OUT OF THE USE OF THIS SOFTWARE AND ITS DOCUMENTATION, EVEN
# IF THE COPYRIGHT HOLDER HAS BEEN ADVISED OF THE POSSIBILITY OF SUCH
# DAMAGE.
#
# THE COPYRIGHT HOLDER SPECIFICALLY DISCLAIMS ANY WARRANTIES, INCLUDING,
# BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND
# FITNESS FOR A PARTICULAR PURPOSE.  THE SOFTWARE PROVIDED HEREUNDER IS
# ON AN "AS IS" BASIS, AND THE COPYRIGHT HOLDER HAS NO OBLIGATION TO
# PROVIDE MAINTENANCE, SUPPORT, UPDATES, ENHANCEMENTS, OR MODIFICATIONS.
"""Module to perform a diff application for fontquery."""

import argparse
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
from typing import Optional
try:
    import fontquery_debug  # noqa: F401
except ModuleNotFoundError:
    pass
try:
    from fontquery import client  # noqa: F401
    LOCAL_NOT_SUPPORTED = False
except ModuleNotFoundError:
    LOCAL_NOT_SUPPORTED = True
from fontquery import htmlformatter  # noqa: F401
from fontquery.cache import FontQueryCache  # noqa: F401
from fontquery.container import ContainerImage  # noqa: F401
from fontquery import utils  # noqa: F401


def get_json(release: str, args: argparse.Namespace) -> str:
    """Get JSON output from fontquery."""
    return utils.run_container_query(release, args, 'json')


def load_json(release: str, args: argparse.Namespace, fcache: bool) -> Optional[str]:
    """Load JSON from cache or query."""
    out = None

    if release == 'local':
        out = get_json(release, args)
    else:
        if not args.disable_update:
            release_normalized = utils.normalize_release(release, args.product)
            c = ContainerImage(args.product, release_normalized, args.verbose)
            c.target = args.target
            if not c.pull(args):
                raise RuntimeError('`podman pull\' failed')
        fqc = FontQueryCache(args.product, release, args.target)
        if args.clean_cache:
            fqc.delete()
        if fcache:
            if args.verbose:
                print('* Reading JSON from cache', file=sys.stderr)
            out = fqc.read()
        if not out:
            out = get_json(release, args)
            if fcache:
                if args.verbose:
                    print('* Storing cache...', file=sys.stderr, end='')
                if fqc.save(out):
                    if args.verbose:
                        print('done', file=sys.stderr)
                else:
                    if args.verbose:
                        print('failed', file=sys.stderr)

    return out


def main():
    """Endpoint to execute fontquery diff program."""
    renderer = htmlformatter.get_renderer()

    parser = argparse.ArgumentParser(
        description='Show difference between releases',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument('-C',
                        '--clean-cache',
                        action='store_true',
                        help='Clean up caches before processing')
    parser.add_argument('--diff-only',
                        action='store_true',
                        help='Show diff only')
    parser.add_argument('--disable-cache',
                        action='store_true',
                        help='Enforce processing everything '
                        'even if not updating')
    parser.add_argument('--disable-update',
                        action='store_true',
                        help='Do not update the container image')
    parser.add_argument('-l',
                        '--lang',
                        action='append',
                        help='Language list to dump fonts data into JSON')
    parser.add_argument('--loose-comparison',
                        action='store_true',
                        help='Do not compare results accurately')
    parser.add_argument('-o', '--output',
                        type=argparse.FileType('w'),
                        default='-',
                        help='Output file')
    parser.add_argument('-P', '--product',
                        default='fedora',
                        choices=['fedora', 'centos'],
                        help='Product name to operate')
    parser.add_argument('-R', '--render',
                        default='text',
                        choices=renderer.keys())
    parser.add_argument('-t',
                        '--target',
                        default='minimal',
                        choices=['minimal', 'extra', 'all'],
                        help='Query fonts from')
    parser.add_argument('-v',
                        '--verbose',
                        action='count',
                        default=0,
                        help='Show more detailed logs')
    parser.add_argument('-V',
                        '--version',
                        action='store_true',
                        help='Show version')
    parser.add_argument('compare_a', nargs='?', help='Release to compare',
                        default='rawhide')
    parser.add_argument('compare_b', nargs='?', help='Release to compare',
                        default='local')

    args = parser.parse_args()
    if args.version:
        print(importlib.metadata.version('fontquery'))
        sys.exit(0)
    if LOCAL_NOT_SUPPORTED:
        raise TypeError('local query feature is not available.')
    if not shutil.which(utils.get_podman_command()):
        print('podman is not installed', file=sys.stderr)
        sys.exit(1)

    if args.lang:
        args.lang = sum([s.split(',') for s in args.lang],[])
    if args.verbose:
        print(f'* Target: {args.target}', file=sys.stderr)
        print(f'* Language: {args.lang}', file=sys.stderr)
        print(file=sys.stderr)

    print('* Comparison between '
          f'{args.compare_a} and {args.compare_b}',
          file=sys.stderr)

    retval_a = load_json(args.compare_a, args,
                         not args.disable_cache and not args.lang)
    retval_b = load_json(args.compare_b, args,
                         not args.disable_cache and not args.lang)

    with args.output:
        output_renderer = renderer[args.render](color=args.output.isatty())
        g = htmlformatter.generate_diff(output_renderer, '',
                                        json.loads(retval_a),
                                        json.loads(retval_b),
                                        not args.loose_comparison,
                                        args.diff_only)
        ret = htmlformatter.write_diff(args.output, g)
    sys.exit(0 if ret else 1)


if __name__ == '__main__':
    main()
