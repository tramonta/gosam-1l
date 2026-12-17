# vim: ts=3:sw=3:expandtab
"""
External libraries needed by the code that GoSam generates:

   Ninja   + OneLOop (avh_olo)   default reduction
   Samurai + OneLOop             rescue system
   QCDLoop (with FF)             alternative scalar integrals for Samurai
                                 (samurai_scalar=1)

Ninja, OneLOop and QCDLoop are downloaded from their authors' sites;
Samurai 2.9.1 is not distributed on its own, so GoSam ships its sources
in vendor/samurai. Everything is built and installed in vendor/.

At its first run gosam.py asks whether it should download and install
these libraries in <GoSam data directory>/vendor or whether the user
wants to link libraries that are already installed. In both cases the
compiler and linker flags are written into GoSam's copy of the template
Makefile.conf (lines LDFLAGS= and FCFLAGS=), so that every process
generated afterwards links them.

Non-interactive use: set the environment variable GOSAM_DEPENDENCIES to
'install' or to the installation prefix of existing libraries.
"""

import datetime
import glob
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from gosam.util.path import gosam_path

#---#[ Sources:
# Pinned source archives, checked with their sha256.
SOURCES = {
   "ninja": {
      "url": "https://github.com/peraro/ninja/releases/download/v1.2.0/"
             "ninja-latest.tar.gz",
      "file": "ninja-1.2.0.tar.gz",
      "sha256": "8907b22454f96fea3ebeeb85f8c17c0d0cc21c281c1b6603f16c7b1583226a62"
   },
   "oneloop": {
      "url": "https://bitbucket.org/hameren/oneloop/get/v3.7.2.tar.gz",
      "file": "oneloop-3.7.2.tar.gz",
      "sha256": "d4efd039292f95ff150dadcd428163d643c6e48c97388eee4a753e57fa002db5"
   },
   "qcdloop": {
      # contains FF 2.0 as well
      "url": "https://qcdloop.fnal.gov/QCDLoop-1.98.tar.gz",
      "file": "QCDLoop-1.98.tar.gz",
      "sha256": "697f1ff5bcb3a19066f1a451db22062b96f3fb854994a7635473c2dfb4149b9f"
   }
}
#---#] Sources:

LIBRARIES = ["ninja", "avh_olo", "samurai", "qcdloop"]

TITLES = {
   "ninja": "Ninja",
   "avh_olo": "OneLOop (avh_olo)",
   "samurai": "Samurai",
   "qcdloop": "QCDLoop"
}

# Fortran module that must be found next to each library (None: no module)
MODULES = {
   "ninja": "ninjago_module",
   "avh_olo": "avh_olo",
   "samurai": "msamurai",
   "qcdloop": None
}

# Libraries to link, in link order. FF may be part of libqcdloop.
LINK_ORDER = ["samurai", "ninja", "qcdloop", "ff", "avh_olo"]
OPTIONAL_LIBS = ["ff"]

PLACEHOLDER_LDFLAGS = "@DEPENDENCIES_LDFLAGS@"
PLACEHOLDER_FCFLAGS = "@DEPENDENCIES_FCFLAGS@"

TEMPLATE_FILES = [
   ("templates", "Makefile.conf"),
   ("olp", "templates", "Makefile.conf")
]

STATE_FILE = "dependencies.conf"

class DependencyError(Exception):
   pass

def message(text):
   print("# ~~~ " + text)
   sys.stdout.flush()

#---#[ State:
def dependencies_dir(*path):
   return gosam_path("vendor", *path)

def template_paths():
   return [gosam_path(*t) for t in TEMPLATE_FILES]

def is_configured():
   """
   True if the template Makefile.conf files already contain the flags.
   """
   for path in template_paths():
      if not os.path.exists(path):
         continue
      with open(path) as f:
         text = f.read()
      if PLACEHOLDER_LDFLAGS in text or PLACEHOLDER_FCFLAGS in text:
         return False
   return True

def write_templates(fcflags, ldflags, description):
   """
   Writes the flags into the template Makefile.conf files.

   The original templates (with placeholders) are kept as
   Makefile.conf.orig so that the setup can be repeated.
   """
   for path in template_paths():
      if not os.path.exists(path):
         continue
      orig = path + ".orig"
      if not os.path.exists(orig):
         shutil.copyfile(path, orig)
      with open(orig) as f:
         text = f.read()
      text = text.replace(PLACEHOLDER_LDFLAGS, ldflags)
      text = text.replace(PLACEHOLDER_FCFLAGS, fcflags)
      with open(path, "w") as f:
         f.write(text)

   with open(dependencies_dir(STATE_FILE), "w") as f:
      f.write("# Dependencies of GoSam, written by gosam.py on %s\n"
            % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
      f.write("# %s\n" % description)
      f.write("fcflags=%s\n" % fcflags)
      f.write("ldflags=%s\n" % ldflags)
#---#] State:

#---#[ Tools:
def fortran_compiler():
   return os.environ.get("FC") or shutil.which("gfortran") or "gfortran"

def cxx_compiler():
   return os.environ.get("CXX") or shutil.which("c++") or "g++"

def cxx_runtime(cxx):
   """
   The library that provides the C++ runtime for the compiler cxx,
   needed to link the static Ninja library with a Fortran compiler.
   """
   try:
      out = subprocess.run([cxx, "--version"], capture_output=True,
            text=True).stdout
   except OSError:
      out = ""
   return "-lc++" if "clang" in out.lower() else "-lstdc++"

def run(cmd, cwd, log, env=None):
   with open(log, "a") as f:
      f.write("\n$ %s\n" % " ".join(shlex.quote(c) for c in cmd))
      f.flush()
      try:
         proc = subprocess.run(cmd, cwd=cwd, stdout=f,
               stderr=subprocess.STDOUT, env=env)
      except OSError as ex:
         raise DependencyError("Cannot run %s in %s: %s" % (cmd[0], cwd, ex))
   if proc.returncode != 0:
      with open(log) as f:
         tail = "".join(f.readlines()[-25:])
      raise DependencyError("Command failed: %s\n(in %s)\n%s\nFull log: %s"
            % (" ".join(cmd), cwd, tail, log))

def fetch(url, target):
   """
   Downloads url into target. curl and wget are preferred: the site of
   QCDLoop refuses the User-Agent of Python's urllib, and some Python
   builds (python.org on macOS) have no CA certificates.
   """
   errors = []
   for tool, args in [("curl", ["-fsSL", "--retry", "2", "-o", target, url]),
         ("wget", ["-q", "-O", target, url])]:
      exe = shutil.which(tool)
      if exe is None:
         continue
      proc = subprocess.run([exe] + args, capture_output=True, text=True)
      if proc.returncode == 0:
         return
      errors.append("%s: %s" % (tool, proc.stderr.strip() or proc.returncode))
   try:
      with urllib.request.urlopen(url, timeout=120) as r, open(target, "wb") as f:
         shutil.copyfileobj(r, f)
      return
   except OSError as ex:
      errors.append("urllib: %s" % ex)
   raise DependencyError("Download of %s failed:\n%s" % (url, "\n".join(errors)))

def download(name, downloads):
   src = SOURCES[name]
   target = os.path.join(downloads, src["file"])
   if not os.path.exists(target):
      message("Downloading %s ..." % src["url"])
      tmp = target + ".part"
      fetch(src["url"], tmp)
      os.rename(tmp, target)
   with open(target, "rb") as f:
      digest = hashlib.sha256(f.read()).hexdigest()
   if digest != src["sha256"]:
      os.remove(target)
      raise DependencyError(
            "The checksum of %s does not match (got %s, expected %s)."
            % (src["file"], digest, src["sha256"]))
   return target

def extract(archive, dest):
   """
   Extracts archive into the new directory dest and returns the path
   of the single top-level directory of the archive.
   """
   if os.path.exists(dest):
      shutil.rmtree(dest)
   os.makedirs(dest)
   with tarfile.open(archive) as tf:
      for member in tf.getmembers():
         p = os.path.normpath(member.name)
         if p.startswith("..") or os.path.isabs(p) or \
               member.issym() or member.islnk():
            raise DependencyError("Unsafe member %r in %s"
                  % (member.name, archive))
      if hasattr(tarfile, "data_filter"):
         tf.extractall(dest, filter="data")
      else:
         tf.extractall(dest)
   # ignore macOS resource forks (._name) shipped in some archives
   entries = [e for e in os.listdir(dest) if not e.startswith("._")]
   if len(entries) == 1 and os.path.isdir(os.path.join(dest, entries[0])):
      return os.path.join(dest, entries[0])
   return dest

def makefile_objects(makefile, var):
   """
   Reads the object files assigned to var in a plain makefile and returns
   the names of the corresponding Fortran 77 sources.
   """
   with open(makefile) as f:
      text = f.read().replace("\\\n", " ")
   m = re.search(r"^\s*%s\s*=(.*)$" % re.escape(var), text, re.M)
   if m is None:
      raise DependencyError("%s not found in %s" % (var, makefile))
   return [os.path.basename(o)[:-2] + ".f" for o in m.group(1).split()
         if o.endswith(".o")]

def configure_file(src, dest, subst):
   """
   Replaces @name@ by subst[name]; fails on unknown names.
   """
   with open(src) as f:
      text = f.read()
   def repl(m):
      if m.group(1) not in subst:
         raise DependencyError("Unknown substitution @%s@ in %s"
               % (m.group(1), src))
      return subst[m.group(1)]
   text = re.sub(r"@([A-Za-z_]+)@", repl, text)
   with open(dest, "w") as f:
      f.write(text)

MODULE_DEF = re.compile(r"^\s*module\s+(?!procedure\b)(\w+)", re.I | re.M)
MODULE_USE = re.compile(r"^\s*use\s*(?:,\s*\w+\s*::)?\s*(\w+)", re.I | re.M)

def compile_order(files):
   """
   Orders Fortran files such that modules are compiled before their use.
   """
   defs = {}
   uses = {}
   for f in files:
      with open(f, errors="replace") as h:
         text = re.sub(r"!.*", "", h.read())
      for m in MODULE_DEF.findall(text):
         defs[m.lower()] = f
      uses[f] = set(u.lower() for u in MODULE_USE.findall(text))
   order = []
   done = set()
   def visit(f, stack):
      if f in done:
         return
      if f in stack:
         raise DependencyError("Circular module dependency at %s" % f)
      for u in sorted(uses[f]):
         g = defs.get(u)
         if g is not None and g != f:
            visit(g, stack | {f})
      done.add(f)
      order.append(f)
   for f in files:
      visit(f, set())
   return order

def build_static_library(name, files, cwd, libdir, moddir, flags, log):
   fc = fortran_compiler()
   os.makedirs(moddir, exist_ok=True)
   objects = []
   for f in compile_order(files):
      obj = os.path.splitext(os.path.basename(f))[0] + ".o"
      run([fc] + flags + ["-fPIC", "-J", moddir, "-I", moddir,
            "-c", f, "-o", obj], cwd, log)
      objects.append(obj)
   lib = os.path.join(libdir, "lib%s.a" % name)
   if os.path.exists(lib):
      os.remove(lib)
   run(["ar", "rc", lib] + objects, cwd, log)
   run(["ranlib", lib], cwd, log)

def has_quad_precision(fc, tmpdir):
   src = os.path.join(tmpdir, "quad.f90")
   with open(src, "w") as f:
      f.write("program q\n  real(kind(1q0)) :: x\n  x = 1q0\nend program q\n")
   proc = subprocess.run([fc, "-c", src, "-o", os.path.join(tmpdir, "quad.o")],
         cwd=tmpdir, capture_output=True)
   return proc.returncode == 0
#---#] Tools:

#---#[ Installation:
def install_all(prefix):
   """
   Downloads and builds the four libraries in prefix.
   Returns (fcflags, ldflags).
   """
   fc = fortran_compiler()
   cxx = cxx_compiler()
   downloads = os.path.join(prefix, "downloads")
   build = os.path.join(prefix, "build")
   libdir = os.path.join(prefix, "lib")
   incdir = os.path.join(prefix, "include")
   sharedir = os.path.join(prefix, "share")
   for d in [downloads, build, libdir, incdir, sharedir]:
      os.makedirs(d, exist_ok=True)
   log = os.path.join(prefix, "install.log")
   with open(log, "w") as f:
      f.write("GoSam dependencies, %s\nFC=%s\nCXX=%s\n"
            % (datetime.datetime.now(), fc, cxx))
   message("Compilers: FC=%s, CXX=%s (log: %s)" % (fc, cxx, log))

   archives = dict((n, download(n, downloads)) for n in SOURCES)

   #---#[ OneLOop:
   message("Building OneLOop ...")
   olo = extract(archives["oneloop"], os.path.join(build, "oneloop"))
   qpkind = "kind(1q0)" if has_quad_precision(fc, build) else ""
   with open(os.path.join(olo, "Config"), "w") as f:
      f.write("FC = %s\nFFLAGS = -O2 -fPIC\nDPKIND = kind(1d0)\n"
            "QPKIND = %s\nTLEVEL = yes\nCPPINTF = no\n" % (fc, qpkind))
   # TLEVEL = yes adds the routines avh_olo_mu_set etc., used by Samurai
   run([sys.executable, "create.py", "source"], olo, log)
   build_static_library("avh_olo", [os.path.join(olo, "avh_olo.f90")], olo,
         libdir, os.path.join(incdir, "avh_olo"), ["-O2"], log)
   #---#] OneLOop:

   #---#[ FF and QCDLoop:
   message("Building FF and QCDLoop ...")
   qcdloop = extract(archives["qcdloop"], os.path.join(build, "qcdloop"))
   ff = os.path.join(qcdloop, "ff")
   ql = os.path.join(qcdloop, "ql")
   ffdata = os.path.join(sharedir, "ff")
   os.makedirs(ffdata, exist_ok=True)
   for dat in ["fferr.dat", "ffperm5.dat", "ffwarn.dat"]:
      shutil.copy(os.path.join(ff, dat), ffdata)
   # ffinit_mine.f reads the data files from a fixed path; point it to
   # ffdata (which may be longer than the original 128 characters)
   ffinit = os.path.join(ff, "ffinit_mine.f")
   with open(ffinit) as f:
      text = f.read()
   text = text.replace("character*128 path,fullname",
         "character*1024 path,fullname")
   text, n = re.subn(r"^(\s+path\s*=\s*)'[^']*'", lambda m: m.group(1) +
         "'%s/'" % ffdata, text, flags=re.M)
   if n != 2:
      raise DependencyError("Unexpected data path in %s" % ffinit)
   with open(ffinit, "w") as f:
      f.write(text)
   f77flags = ["-O2", "-ffixed-line-length-none", "-fno-bounds-check",
         "-std=legacy"]
   ffmake = os.path.join(ff, "makefile")
   build_static_library("ff",
         [os.path.join(ff, s) for s in makefile_objects(ffmake, "OBJS") +
            makefile_objects(ffmake, "AAOBJS")],
         ff, libdir, os.path.join(build, "ff-mod"), f77flags + ["-I" + ff], log)
   build_static_library("qcdloop",
         [os.path.join(ql, s) for s in
            makefile_objects(os.path.join(ql, "makefile"), "OBJS")],
         ql, libdir, os.path.join(build, "ql-mod"),
         f77flags + ["-I" + ql, "-I" + ff], log)
   #---#] FF and QCDLoop:

   #---#[ Samurai:
   message("Building Samurai ...")
   sam = os.path.join(build, "samurai")
   if os.path.exists(sam):
      shutil.rmtree(sam)
   shutil.copytree(dependencies_dir("samurai"), sam)
   on, off = "    ", "!AC!"
   subst = {
         "fortran_real_kind": "kind(1.0d0)",
         "case_with_avh": on, "case_wout_avh": off,
         "case_with_ql": on, "case_wout_ql": off,
         "case_with_lt": off, "case_wout_lt": on
      }
   for src in glob.glob(os.path.join(sam, "*.f90.in")):
      configure_file(src, src[:-3], subst)
   with open(os.path.join(sam, "SOURCES")) as f:
      samurai_sources = f.read().split()
   build_static_library("samurai",
         [os.path.join(sam, s) for s in samurai_sources],
         sam, libdir, os.path.join(incdir, "samurai"),
         ["-O2", "-ffree-line-length-none", "-I" + os.path.join(incdir, "avh_olo")],
         log)
   #---#] Samurai:

   #---#[ Ninja:
   message("Building Ninja ...")
   nin = extract(archives["ninja"], os.path.join(build, "ninja"))
   # On case-insensitive file systems (macOS) the file VERSION hides the
   # C++ header <version>; configure does not need it.
   if os.path.exists(os.path.join(nin, "VERSION")):
      os.rename(os.path.join(nin, "VERSION"), os.path.join(nin, "VERSION.ninja"))
   env = dict(os.environ)
   env.update({"FC": fc, "CXX": cxx,
         "FCFLAGS": "-O2 -fPIC", "CXXFLAGS": "-O2 -fPIC",
         "FCINCLUDE": "-I" + os.path.join(incdir, "avh_olo")})
   run(["./configure", "--prefix=" + prefix,
         "--includedir=" + os.path.join(incdir, "ninja"),
         "--disable-shared", "--enable-static",
         "--with-avholo=-L%s -lavh_olo" % libdir], nin, log, env=env)
   # serial: Ninja's Makefile misses dependencies on Fortran modules
   run(["make"], nin, log, env=env)
   run(["make", "install"], nin, log, env=env)
   ninja_mod = find_file(prefix, MODULES["ninja"] + ".mod")
   if ninja_mod is None:
      raise DependencyError("Ninja was installed without its Fortran module.")
   #---#] Ninja:

   moddirs = [os.path.dirname(ninja_mod), os.path.join(incdir, "samurai"),
         os.path.join(incdir, "avh_olo")]
   fcflags = " ".join("-I" + d for d in unique(moddirs))
   ldflags = " ".join(["-L" + libdir, "-lsamurai", "-lninja", "-lqcdloop",
         "-lff", "-lavh_olo", cxx_runtime(cxx)])
   shutil.rmtree(build, ignore_errors=True)
   return fcflags, ldflags
#---#] Installation:

#---#[ Existing libraries:
LIB_SUFFIXES = [".a", ".so", ".dylib"]

def unique(seq):
   result = []
   for x in seq:
      if x not in result:
         result.append(x)
   return result

def find_file(root, name):
   for dirpath, dirnames, filenames in os.walk(root):
      dirnames[:] = [d for d in dirnames if not d.startswith(".")]
      if name in filenames:
         return os.path.join(dirpath, name)
   return None

def find_library(root, lib):
   """
   Looks for lib<lib>.{a,so,dylib} below root. Returns (directory, shared).
   """
   for dirpath, dirnames, filenames in os.walk(root):
      dirnames[:] = [d for d in dirnames if not d.startswith(".")]
      for suffix in LIB_SUFFIXES:
         if "lib%s%s" % (lib, suffix) in filenames:
            shared = any("lib%s%s" % (lib, s) in filenames
                  for s in [".so", ".dylib"])
            return dirpath, shared
   return None, False

def flags_from_locations(libdirs, moddirs, shared_libs, static_ninja):
   fcflags = " ".join("-I" + d for d in unique(moddirs))
   ld = []
   for d in unique(libdirs.values()):
      ld.append("-L" + d)
      if any(shared_libs.get(l) and libdirs[l] == d for l in libdirs):
         ld.append("-Wl,-rpath," + d)
   ld += ["-l" + l for l in LINK_ORDER if l in libdirs]
   if static_ninja:
      ld.append(cxx_runtime(cxx_compiler()))
   return fcflags, " ".join(ld)

def locate_existing(prefix, ask):
   """
   Finds the four libraries (and their Fortran modules) below prefix.
   For each one that is not found, ask(title) is called; it returns
   a directory to search or None to give up.
   """
   libdirs = {}
   moddirs = []
   shared_libs = {}
   for lib in LIBRARIES + OPTIONAL_LIBS:
      root = prefix
      while True:
         libdir, shared = find_library(root, lib) if root else (None, False)
         mod = MODULES.get(lib)
         modfile = None
         if libdir is not None and mod is not None:
            modfile = find_file(root, mod + ".mod") or \
                  find_file(os.path.dirname(libdir), mod + ".mod")
         if libdir is not None and (mod is None or modfile is not None):
            libdirs[lib] = libdir
            shared_libs[lib] = shared
            if modfile is not None:
               moddirs.append(os.path.dirname(modfile))
            message("%-18s found in %s" % (TITLES.get(lib, lib), libdir))
            break
         if lib in OPTIONAL_LIBS:
            break
         what = "lib%s" % lib + ("" if mod is None else " and %s.mod" % mod)
         root = ask("%s (%s) was not found below %s."
               % (TITLES[lib], what, root))
         if root is None:
            raise DependencyError("%s not found." % TITLES[lib])
   static_ninja = not shared_libs.get("ninja", False)
   return flags_from_locations(libdirs, moddirs, shared_libs, static_ninja)

#---#] Existing libraries:

#---#[ Check:
TEST_PROGRAM = """\
program gosam_dependencies_test
   use avh_olo, only: olo_onshell
   use msamurai, only: initsamurai
   use ninjago_module, only: ninja_set_verbosity
   implicit none
   call olo_onshell(1.0d-8)
   call qlinit()
   call ninja_set_verbosity(0)
end program gosam_dependencies_test
"""

def check_flags(fcflags, ldflags):
   """
   Compiles and links a small program against the libraries.
   Returns (ok, compiler output).
   """
   fc = fortran_compiler()
   tmp = tempfile.mkdtemp(prefix="gosam-deps-")
   try:
      with open(os.path.join(tmp, "test.f90"), "w") as f:
         f.write(TEST_PROGRAM)
      cmd = [fc] + shlex.split(fcflags) + ["test.f90", "-o", "test"] + \
            shlex.split(ldflags)
      proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
      return proc.returncode == 0, " ".join(cmd) + "\n" + \
            proc.stdout + proc.stderr
   finally:
      shutil.rmtree(tmp, ignore_errors=True)
#---#] Check:

#---#[ Setup:
INTRO = """\
GoSam needs four external libraries for the generated code:
   Ninja + OneLOop    (default reduction)
   Samurai + OneLOop  (rescue system)
   QCDLoop            (optional scalar integrals for Samurai)

  [1] download them and install them in
      %s   (default)
  [2] use libraries that are already installed
"""

def ask(prompt, default=""):
   try:
      answer = input(prompt + (" [%s]: " % default if default else ": "))
   except EOFError:
      answer = ""
   return answer.strip() or default

def setup(choice=None):
   """
   Sets up the dependencies and writes their flags into the templates.

   choice: None (ask, or use GOSAM_DEPENDENCIES), 'install', or the
   installation prefix of existing libraries.
   """
   target = dependencies_dir()
   if not os.access(gosam_path(), os.W_OK):
      raise DependencyError(
            "GoSam cannot write into its data directory %s.\n"
            "Run gosam.py --setup-dependencies once with write permission\n"
            "there, or install GoSam with --prefix in a directory of yours."
            % gosam_path())

   interactive = False
   if choice is None:
      choice = os.environ.get("GOSAM_DEPENDENCIES")
   if choice is None:
      if sys.stdin.isatty():
         interactive = True
         print(INTRO % target)
         answer = ask("Your choice", "1")
         choice = "install" if answer in ("1", "install") else "existing"
      else:
         message("No terminal: installing the dependencies "
               "(set GOSAM_DEPENDENCIES to choose).")
         choice = "install"

   if choice == "install":
      os.makedirs(target, exist_ok=True)
      fcflags, ldflags = install_all(target)
      description = "installed by GoSam in %s" % target
   else:
      if choice == "existing":
         print("Give the installation prefix of the libraries, i.e. the\n"
               "directory below which lib*.a/.so/.dylib and the Fortran *.mod\n"
               "files are.")
         choice = os.path.expanduser(ask("Prefix"))
      prefix = os.path.abspath(os.path.expanduser(choice))
      if not os.path.isdir(prefix):
         raise DependencyError("%s is not a directory." % prefix)
      def ask_dir(text):
         if not interactive:
            return None
         print(text)
         d = ask("Directory to search (empty to abort)")
         return os.path.abspath(os.path.expanduser(d)) if d else None
      fcflags, ldflags = locate_existing(prefix, ask_dir)
      description = "existing libraries below %s" % prefix

   message("Checking the libraries with a test program ...")
   ok, output = check_flags(fcflags, ldflags)
   if not ok:
      raise DependencyError("The test program could not be built:\n" + output)

   os.makedirs(target, exist_ok=True)
   write_templates(fcflags, ldflags, description)
   message("FCFLAGS: " + fcflags)
   message("LDFLAGS: " + ldflags)
   message("Written into %s" % ", ".join(template_paths()))
   message("Run 'gosam.py --setup-dependencies' to change them.")

def ensure_configured():
   """
   Called before GoSam generates a process.
   """
   if is_configured():
      return
   message("The external libraries of GoSam are not set up yet.")
   try:
      setup()
   except DependencyError as ex:
      print("==> Setting up the dependencies failed:\n" + str(ex))
      sys.exit(1)
#---#] Setup:
