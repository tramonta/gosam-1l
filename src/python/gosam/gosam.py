#!/usr/bin/env python3
# vim: ts=3:sw=3:expandtab

import sys
import os

# Python 3 randomises the hashes of strings at each start, which changes the
# iteration order of sets and therefore the generated code from run to run.
# Restart with a fixed seed so that the output is reproducible.
if os.environ.get("PYTHONHASHSEED") != "0":
   os.environ["PYTHONHASHSEED"] = "0"
   os.execv(sys.executable, [sys.executable] + sys.argv)

### [line replaced by setup.py - do not delete]

import gosam.app.main as main
import gosam.app.olp as olp
import traceback
import gosam.util.tools
import gosam.properties
import gosam.installation

def report_crash(exc, stack, fname="gosam.crashed"):
   import os
   import platform
   import xml.parsers.expat as expat

   from math import log
   from gosam.util.tools import POSTMORTEM_LOG, POSTMORTEM_CFG, POSTMORTEM_DO

   def emit(*args, **opts):
      topic = " ".join(args)
      f.write("---#[ %s:\n" % topic)
      msg = "\n".join(map(str, args))
      if len(opts) > 0:
         ml = max(list(map(len, list(opts.keys()))))
         fmt = "\n * %%%ds: %%s" % ml
         for key in sorted(opts.keys()):
            msg += fmt % (key, opts[key])
      f.write(msg)
      f.write("\n")
      f.write("---#] %s:\n" % topic)

   f = open(fname, 'w')
   f.write("---#[ COMMAND LINE ARGUMENTS:\n")
   f.write(" ".join(map(repr, sys.argv[1:])) + "\n")
   f.write("---#] COMMAND LINE ARGUMENTS:\n")
   f.write("---#[ MESSAGES:\n")
   for msg in POSTMORTEM_LOG:
      f.write(msg + "\n")
   f.write("---#] MESSAGES:\n")
   if exc is not None:
      f.write("---#[ LAST WORDS:\n")
      f.write(str(exc) + "\n")
      f.write("---#] LAST WORDS:\n")
   if stack is not None:
      f.write("---#[ STACK:\n")
      for idx, line in enumerate(traceback.format_tb(sys.exc_info()[2])):
         f.write("[%3d] %s" % (idx, line))
      f.write("---#] STACK:\n")
   if POSTMORTEM_CFG is not None:
      if "user.setup" in POSTMORTEM_CFG:
         POSTMORTEM_CFG._del("user.setup")
      f.write("---#[ CONFIG:\n")
      POSTMORTEM_CFG.list(f)
      f.write("---#] CONFIG:\n")
      f.write("---#[ ENABLED EXTENSIONS:\n")
      gosam.properties.getExtensions(POSTMORTEM_CFG)
      f.write("---#] ENABLED EXTENSIONS:\n")

   emit("Platform",
         platform_short=sys.platform,
         platform_long=platform.platform(),
         machine=platform.machine(),
         processor=platform.processor(),
         version=platform.version(),

         maxunicode=sys.maxunicode,
         maxint=int(log(sys.maxsize)/log(2))+1,
         maxsize=int(log(sys.maxsize)/log(2))+1
      )


   if sys.platform.startswith('linux'):
      emit("Linux",
            libc=" ".join(platform.libc_ver()),
            distribution="%s %s (%s)"
               % platform.linux_distribution()
      )
   elif sys.platform.startswith('win'):
      emit("Windows",
            version=platform.win32_ver()
         )
   elif sys.platform.startswith('darwin'):
      emit("Mac OS",
            version=platform.mac_ver()
         )
   elif sys.platform.startswith('java'):
      emit("Java",
            version=platform.java_ver()
         )

   emit("Python",
         version=platform.python_version(),
         revision=platform.python_revision(),
         hexversion="0x%08x" % sys.hexversion,
         build_date=platform.python_build()[1],
         compiler=platform.python_compiler(),
         branch=platform.python_branch(),
         implementation=platform.python_implementation()
      )

   xmlp = expat.ParserCreate()

   emit("XML Parser (Expat)",
         version = ".".join(map(str,expat.version_info)),
         encoding = expat.native_encoding,
         returns_unicode = getattr(xmlp, "returns_unicode", True)
      )

   emit("GoSam",
         version = ".".join(map(str, gosam.installation.GOSAM_VERSION)),
         revision = str(gosam.installation.GOSAM_REVISION),
         maintainer = "%s <%s>" % 
            (gosam.installation.INFO["maintainer"],
               gosam.installation.INFO["maintainer_email"]),
         author = "%s <%s>" %
            (gosam.installation.INFO["author"],
               gosam.installation.INFO["author_email"]),
         url = gosam.installation.INFO["url"])

   f.close()

   print("A detailed crash report has been written to '%s'." % fname)
   print("Please, attach this file when you contact the authors.")
   POSTMORTEM_DO = False

if __name__ == "__main__":
   argv = sys.argv[:]
   EXIT_CODE = 0

   try:
      if "--olp" in argv[1:]:
         argv.remove("--olp")
         olp.main(argv)
      else:
         main.main(argv)
   except SystemExit as ex:
      if len(ex.args) > 0:
         report_crash(ex, sys.exc_info()[2])
         EXIT_CODE = 1
   except BaseException as ex:
      print("===> Unexpected error: %s" % ex)
      print(traceback.format_tb(sys.exc_info()[2])[-1])
      report_crash(ex, sys.exc_info()[2])
      EXIT_CODE = 1

   if gosam.util.tools.POSTMORTEM_DO:
      report_crash(None, None)

   sys.exit(EXIT_CODE)
