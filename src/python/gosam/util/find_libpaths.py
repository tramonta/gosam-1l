# vim:ts=3:sw=3:expandtab

from gosam.util.config import Configurator, OPTIONAL, REQUIRED

components = {
# Ninja, OneLOop, Samurai and QCDLoop are set up by
# gosam.util.dependencies (at the first run of gosam.py).
               "Fortran": OPTIONAL,
               "Form": REQUIRED,
               "QGraf": REQUIRED,
               "Java": OPTIONAL,
               "SymPy": OPTIONAL
             }

def find_libraries(hints={}, return_config=False):
   """
   Return a dict of linkage and include paths
   of the external libraries.

   """

   config = Configurator(hints, **components)

   cdict = {}
   config.store(cdict)

   if return_config:
      return cdict,config
   else:
      return cdict

