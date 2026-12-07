"""Build the submission helper's Docker image and, with --push, publish it for contributors.

Usage: python qvbs/scripts/publish_submit_image.py [--image ghcr.io/ahartmanns/qvbs-submit] [--platforms ...]
                                                  [--push [--force]] [--allow-dirty]

Contributors get the helper with `docker pull ghcr.io/ahartmanns/qvbs-submit` (contributing.html, "The submission
helper"). The image contains the scripts, schemas, website and groups.json of the commit it was built from, so publish
it again when the version changes or when contributors need a change to those files (e.g. a new group).

Without --push, the image is only built (for this machine's platform unless --platforms is given) and tagged
<image>:<VERSION> and <image>:latest locally, to test it first. With --push, it is built for linux/amd64 and pushed
under both tags; Docker on Apple silicon runs that image too (emulated). A native arm64 image needs
--platforms linux/amd64,linux/arm64 and a builder that can build arm64 (Docker Desktop on macOS can; elsewhere install
emulation with `docker run --privileged --rm tonistiigi/binfmt --install arm64`); the arm64 image is untested so far. Pushing needs a login first, which this script does not do:
  docker login ghcr.io -u <GitHub user>     (password: a personal access token with the write:packages scope)
After the first push, make the package public on GitHub (the package's settings, "Change visibility"), otherwise
contributors cannot pull it.

The image must match a commit: the script refuses files in the image that differ from HEAD, unless --allow-dirty
(for a local test). It refuses to overwrite a version that is already published, unless --force.
"""

import argparse
import os
import subprocess
import sys

from qvbs_common import QVBS_ROOT

DEFAULT_IMAGE = "ghcr.io/ahartmanns/qvbs-submit"
SOURCE = "https://github.com/ahartmanns/qcomp"
PUSH_PLATFORMS = "linux/amd64"
# What submit/Dockerfile copies into the image (qvbs/.dockerignore leaves out __pycache__ and the tests).
IMAGE_PATHS = ["schema", "scripts", "site", "submit", "index.html", "groups.json", "cpu-data.json", "presets.json",
	"VERSION", ".dockerignore"]


def git(*args):
	return subprocess.run(["git", "-C", QVBS_ROOT] + list(args), check=True, capture_output=True, text=True).stdout


def dirty_files():
	"""Changed or untracked files under the paths that end up in the image."""
	out = git("status", "--porcelain", "--untracked-files=all", "--", *IMAGE_PATHS)
	return [line[3:] for line in out.splitlines() if "__pycache__" not in line and "/tests/" not in line]


def build_command(image, version, revision, platforms, push):
	cmd = ["docker", "buildx", "build", "-f", os.path.join(QVBS_ROOT, "submit", "Dockerfile"),
		"--build-arg", "IMAGE_NAME=%s:%s" % (image, version),
		"--label", "org.opencontainers.image.source=" + SOURCE,
		"--label", "org.opencontainers.image.version=" + version,
		"--label", "org.opencontainers.image.revision=" + revision,
		"--label", "org.opencontainers.image.title=QVBS submission helper",
		"--label", "org.opencontainers.image.description=A local web form for adding a model to the Quantitative "
			"Verification Benchmark Set, with Storm for characteristics and reference results.",
		"-t", "%s:%s" % (image, version), "-t", "%s:latest" % image]
	if platforms:
		cmd += ["--platform", platforms]
	cmd += ["--push"] if push else ["--load"] if not platforms or "," not in platforms else []
	return cmd + [QVBS_ROOT]


def published(image, version):
	r = subprocess.run(["docker", "manifest", "inspect", "%s:%s" % (image, version)], capture_output=True, text=True)
	return r.returncode == 0


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--image", default=DEFAULT_IMAGE, help="image name without tag (default: %(default)s)")
	ap.add_argument("--platforms", default=None, help="e.g. linux/amd64,linux/arm64 (default: this machine's "
		"platform, or %s with --push)" % PUSH_PLATFORMS)
	ap.add_argument("--push", action="store_true", help="push the image (after docker login)")
	ap.add_argument("--force", action="store_true", help="overwrite a version that is already published")
	ap.add_argument("--allow-dirty", action="store_true", help="build from files that differ from HEAD (not with --push)")
	args = ap.parse_args(argv)
	version = open(os.path.join(QVBS_ROOT, "VERSION"), encoding="utf-8").read().strip()
	revision = git("rev-parse", "HEAD").strip()
	dirty = dirty_files()
	if dirty and (args.push or not args.allow_dirty):
		print("These files in the image differ from HEAD; commit them first%s:" %
			("" if args.push else " or pass --allow-dirty for a local test"), file=sys.stderr)
		for f in dirty:
			print("  " + f, file=sys.stderr)
		return 1
	if args.push and not args.force and published(args.image, version):
		print("%s:%s is already published; increase VERSION or pass --force" % (args.image, version), file=sys.stderr)
		return 1
	platforms = args.platforms or (PUSH_PLATFORMS if args.push else None)
	cmd = build_command(args.image, version, revision, platforms, args.push)
	print(" ".join(cmd), flush=True)
	r = subprocess.run(cmd)
	if r.returncode != 0:
		return r.returncode
	if args.push:
		print("\nPublished %s:%s and %s:latest (commit %s)." % (args.image, version, args.image, revision[:7]))
		print("If this was the first push, make the package public on GitHub (package settings, Change visibility).")
	else:
		print("\nBuilt %s:%s and %s:latest locally. Test it in a model folder with:" % (args.image, version, args.image))
		print('  docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" %s:%s' % (args.image, version))
	return 0


if __name__ == "__main__":
	sys.exit(main())
