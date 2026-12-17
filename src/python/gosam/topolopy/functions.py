# vim: ts=3:sw=3:expandtab

import imp
import os.path
import shutil

import gosam.properties

from gosam.topolopy.objects import Diagram, Propagator, Leg, LoopCache
import gosam.topolopy.userlib
from gosam.util.config import GoSamConfigError
from gosam.util.tools import error, warning, debug

def setup_list(prop, conf, loop_order=None):
   result = []
   properties = []
   if loop_order:
      try:
         properties = conf.getNestedListProperty(prop)[ int(loop_order) - 2 ]
      except IndexError:
         return result
   else:
      properties = conf.getListProperty(prop)
   for r in properties:
      if r=='':
         continue
      if ":" in r:
         boundaries = r.split(":")
         if len(boundaries) == 1:
            a = int(boundaries[0])
            b = a + 1
            c = 1
         elif len(boundaries) == 2:
            a = int(boundaries[0])
            b = int(boundaries[1])+1
            c = 1
         elif len(boundaries) == 3:
            a = int(boundaries[0])
            b = int(boundaries[1])+1
            c = int(boundaries[2])
         else:
            error("Invalid range: %r" % r)
         result.extend(list(range(a,b,c)))
      else:
         result.append(int(r))
   return result

def setup_filter(prop, conf, model, loop_order=None):
   generate_ct_internal = conf.getBooleanProperty("generate_ct_internal")
   qcd_in_ew = conf.getBooleanProperty("olp.qcd_in_ew")
   locs = {}
   globs = globals().copy()

   globs.update(model.particles)
   globs["_"] = None

   quarks = []
   leptons = []
   fermions = []
   bosons = []
   
   #if generate_ct_internal and prop._name=='filter.nlo':
       #try:
            #if len(conf["filter.nlo"])==0:
                #conf["filter.nlo"]='lambda d: d.iprop(Cx)==0'
            #else:
                #conf["filter.nlo"]+='and d.iprop(Cx)==0'
       #except:
           ##conf["filter.nlo"]='lambda d: d.iprop(Cx)==0'
           #conf.setProperty("filter.nlo",'lambda d: d.iprop(Cx)==0')
           
           
   #gosam.properties.filter_nlo_diagrams.setProperty('lambda d: d.iprop(g)==0')           
   #gosam.properties.
   #prop._default='lambda d: d.iprop(Cx)==0'
   #print conf["filter.nlo"]


   for name, prtcl in list(model.particles.items()):
      tsp = prtcl.getSpin()
      clr = prtcl.getColor()
      
      if tsp % 2 == 1:
         fermions.append(name)
      else:
         bosons.append(name)
      if abs(tsp) == 1 and abs(clr) == 3:
         quarks.append(name)
      if abs(tsp) == 1 and abs(clr) == 1:
         leptons.append(name)
         

   gosam.topolopy.userlib.QUARKS = quarks
   gosam.topolopy.userlib.LEPTONS = leptons
   gosam.topolopy.userlib.FERMIONS = fermions
   gosam.topolopy.userlib.BOSONS = bosons

   for name in dir(gosam.topolopy.userlib):
      if name.startswith("_"):
         continue
      globs[name] = getattr(gosam.topolopy.userlib, name)

   fltr_mod_file = conf.getProperty(gosam.properties.filter_module).strip()
   if fltr_mod_file:
      try:
         fltr_mod_file=os.path.expanduser(os.path.expandvars(fltr_mod_file))
         exec(compile(open(fltr_mod_file, "rb").read(), fltr_mod_file, 'exec'), globs, globs)
      except IOError as ex:
         error("Problems reading filter module %r: %s" %
               (fltr_mod_file, str(ex)))
      except SyntaxError as ex:
         error("Syntax error while reading filter module %r [%d:%d]: %s" % 
               (ex.filename, ex.lineno, ex.offset, ex.msg),
               ex.text)

   if loop_order:
      try:
         fltr = conf.getNestedListProperty(prop)[ int(loop_order) - 2 ]
      except IndexError:
         return lambda d: True
   else:
      fltr = conf.getProperty(prop)

   if len(fltr.strip()):
      try:
         user_fltr = eval(fltr, globs)
      except SyntaxError as ex:
         error("Option %s is not a valid expression" % prop)
   else:
      user_fltr = lambda d: True

   # vacpol=false (model sqed_ct): drop the one-loop diagrams without a
   # photon in the loop, i.e. the closed loops of charged matter
   if prop is gosam.properties.filter_nlo_diagrams and \
         not conf.getBooleanProperty(gosam.properties.vacuum_polarisation, True):
      photon = globs["A"]
      return lambda d: user_fltr(d) and d.chord(photon) > 0
   return user_fltr

def analyze_tree_diagrams(diagrams, model, conf, filter_flags = None):
   zero = gosam.util.tools.getZeroes(conf)
   lst = setup_list(gosam.properties.select_lo_diagrams, conf)
   fltr = setup_filter(gosam.properties.filter_lo_diagrams, conf, model)
   keep = []
   lose = []
   signs = {}
   # flows = {}

   for idx, diagram in list(diagrams.items()):

      if lst:
         if idx not in lst:
            lose.append(idx)
            continue

      if diagram.EHCfound():
         conf["ehc"]=True

      if diagram.YUKAWAfound():
         conf["yukawa"]=True

      if analyze_diagram(diagram, zero, fltr):
         keep.append(idx)

         if filter_flags is not None:
            for flag in diagram.filter_flags:
               if flag not in filter_flags:
                  filter_flags[flag] = [idx]
               else:
                  filter_flags[flag].append(idx)
      else:
         lose.append(idx)


      signs[idx] = diagram.sign()
   #   flows[idx] = diagram.fermion_flow()
   #keep.remove(1)
   #lose.append(1)
   #keep.remove(3)
   #lose.append(3)

   debug("After analyzing tree diagrams: keeping %d, purging %d" % 
         (len(keep), len(lose)))
   return keep, signs #, flows

def analyze_loop_diagrams(diagrams, model, conf, onshell,
      quark_masses = None, complex_masses=None, filter_flags = None, massive_bubbles = {}):
   zero = gosam.util.tools.getZeroes(conf)
   lst = setup_list(gosam.properties.select_nlo_diagrams, conf)
   fltr = setup_filter(gosam.properties.filter_nlo_diagrams, conf, model)
   keep = []
   keep_tot = []
   lose = []
   max_rank = 0

   loopcache     = LoopCache()
   loopcache_tot = LoopCache()

   for idx, diagram in list(diagrams.items()):
      if lst:
         if idx not in lst:
            lose.append(idx)
            continue
      if analyze_diagram(diagram, zero, fltr):
         # check for massive quarks first. Even though the
         # diagram might fail the next test it contributes
         # to the renormalization of the gluon wave function.
         if quark_masses is not None:
            for qm in diagram.QuarkBubbleMasses():
               if qm not in quark_masses:
                  quark_masses.append(qm)
         if complex_masses is not None:
            for cqm in diagram.ComplexQuarkBubbleMasses():
               if cqm not in complex_masses:
                  complex_masses.append(cqm)
               if cqm=='0' and complex_masses[len(complex_masses)-1]!='0' and (len(complex_masses) % 2)==1:
                  complex_masses.append(cqm)
         
         cx=False
         for prop in list(diagram._propagators.items()):
             if prop[1].field=='Cx':
                 cx=True
                 
         if not cx:
           if diagram.onshell() > 0:
              lose.append(idx)
           else:
              keep.append(idx)
              keep_tot.append(idx)
              loopcache_tot.add(diagram, idx)

              diagram.isMassiveBubble(idx, massive_bubbles)

              if filter_flags is not None:
                 for flag in diagram.filter_flags:
                    if flag not in filter_flags:
                       filter_flags[flag] = [idx]
                    else:
                       filter_flags[flag].append(idx)
              rk = diagram.rank()
              if rk > max_rank:
                 max_rank = rk
               
        
         #for prop in diagram._propagators.items():
             #if prop[1].field=='Cx':
                 #keep.remove(idx)
                 #keep_tot.remove(idx)
                 #lose.append(idx)
                 #break
        
      else:
         lose.append(idx)

   debug("After analyzing loop diagrams: keeping %d, purging %d" % 
            (len(keep_tot), len(lose)))

#--- new start

   props=[]
   eprops = {}
   for idx in keep:
     props.append([idx,str(diagrams[idx].getLoopIntegral())+','+str(diagrams[idx].rank())])

   if conf.getProperty(gosam.properties.sum_diagrams):   
      for i,item in props:
         for j,jtem in props:
            if item == jtem and j>i:
               if j not in lose:
                  lose.append(j)
                  keep.remove(j)
                  if i not in eprops:
                     eprops[i]=[j]
                  else:
                     eprops[i].append(j)
   for idx in keep:
      loopcache.add(diagrams[idx], idx)
      if idx not in list(eprops.keys()):
         eprops[idx]=[idx]
      else:
         eprops[idx].append(idx)
#--- new end

   debug("After analyzing loop diagrams and diagram sum: keeping %d, purging %d" % 
            (len(keep), len(lose)))

   conf["__max_rank__"] = max_rank

   return keep, keep_tot, eprops, loopcache, loopcache_tot



def analyze_higher_loop_diagrams(diagrams, model, conf, onshell, loop_order,
      quark_masses = None, complex_masses=None, filter_flags = None, massive_bubbles = {}):
   zero = gosam.util.tools.getZeroes(conf)
   lst = setup_list(gosam.properties.select_higher_diagrams, conf, loop_order)
   fltr = setup_filter(gosam.properties.filter_higher_diagrams, conf, model, loop_order)
   keep = []
   keep_tot = []
   lose = []
   max_rank = 0
   

   loopcache     = LoopCache()
   loopcache_tot = LoopCache()
   
   for idx, diagram in list(diagrams.items()):
      if lst:
         if idx not in lst:
            lose.append(idx)
            continue
      #keep.append(idx)
      if analyze_higher_loop_diagram(diagram, zero, fltr):
         keep.append(idx)
         keep_tot.append(idx)
         # check for massive quarks first. Even though the
         # diagram might fail the next test it contributes
         # to the renormalization of the gluon wave function.
         #if quark_masses is not None:
            #for qm in diagram.QuarkBubbleMasses():
               #if qm not in quark_masses:
                  #quark_masses.append(qm)
         #if complex_masses is not None:
            #for cqm in diagram.ComplexQuarkBubbleMasses():
               #if cqm not in complex_masses:
                  #complex_masses.append(cqm)
               #if cqm=='0' and complex_masses[len(complex_masses)-1]!='0' and (len(complex_masses) % 2)==1:
                  #complex_masses.append(cqm)

         #if diagram.onshell() > 0:
            ##lose.append(idx)
            #keep.append(idx)
            #keep_tot.append(idx)
         #else:
            #keep.append(idx)
            #keep_tot.append(idx)
#            loopcache_tot.add(diagram, idx)

            ##diagram.isMassiveBubble(idx, massive_bubbles)

            #if filter_flags is not None:
               #for flag in diagram.filter_flags:
                  #if flag not in filter_flags:
                     #filter_flags[flag] = [idx]
                  #else:
                     #filter_flags[flag].append(idx)
            #rk = diagram.rank()
            #if rk > max_rank:
               #max_rank = rk
      else:
         lose.append(idx)
   #keep_tot = keep
   debug("After analyzing %sloop diagrams: keeping %s, purging %s" %
            (loop_order, len(keep_tot), len(lose)))

#--- new start

   props=[]
   eprops = {}
   #for idx in keep:
     #props.append([idx,str(diagrams[idx].getLoopIntegral())+','+str(diagrams[idx].rank())])

   #if conf.getProperty(gosam.properties.sum_diagrams):   
      #for i,item in props:
         #for j,jtem in props:
            #if item == jtem and j>i:
               #if j not in lose:
                  #lose.append(j)
                  #keep.remove(j)
                  #if i not in eprops:
                     #eprops[i]=[j]
                  #else:
                     #eprops[i].append(j)
                  
   #for idx in keep:
      #loopcache.add(diagrams[idx], idx)
      #if idx not in eprops.keys():
         #eprops[idx]=[idx]
      #else:
         #eprops[idx].append(idx)
#--- new end

   debug("After analyzing %sloop diagrams and diagram sum: keeping %d, purging %d" %
            (loop_order, len(keep), len(lose)))
 
   #conf["__max_rank__"] = max_rank

   return keep, keep_tot




def analyze_ct_diagrams(diagrams, model, conf, filter_flags = None):
   zero = gosam.util.tools.getZeroes(conf)
   lst = setup_list(gosam.properties.select_lo_diagrams, conf)
   fltr = setup_filter(gosam.properties.filter_lo_diagrams, conf, model)
   keep = []
   lose = []
   signs = {}
   # flows = {}

   for idx, diagram in list(diagrams.items()):

      if lst:
         if idx not in lst:
            lose.append(idx)
            continue

      if diagram.EHCfound():
         conf["ehc"]=True

      if analyze_diagram(diagram, zero, fltr):
         keep.append(idx)

         if filter_flags is not None:
            for flag in diagram.filter_flags:
               if flag not in filter_flags:
                  filter_flags[flag] = [idx]
               else:
                  filter_flags[flag].append(idx)
      else:
         lose.append(idx)

      for prop in list(diagram._propagators.items()):
          if str(prop[1]._mom).find('kx')>=0 and len(str(prop[1]._mom))<=6:
              try:
                keep.remove(idx)
                lose.append(idx)
              except:
                pass


      signs[idx] = diagram.sign()
      
   #keep.remove(1)
   #lose.append(1)
   #keep.remove(2)
   #lose.append(2)
   #keep.remove(3)
   #lose.append(3)
   #keep.remove(4)
   #lose.append(4)
   #keep.remove(5)
   #lose.append(5)
   #keep.remove(8)
   #lose.append(8)   
   #keep.remove(10)
   #lose.append(10)
   #   flows[idx] = diagram.fermion_flow()

   debug("After analyzing ct diagrams: keeping %d, purging %d" % 
         (len(keep), len(lose)))

   return keep, signs #, flows

def analyze_diagram(diagram, zero, fltr):
   if diagram.colorforbidden1loop():
      return False
   diagram.substituteZero(zero)

   if isinstance(fltr, list):
      result = False
      flags = []
      for key, predicate in enumerate(fltr):
         if predicate(diagram):
            flags.append(str(key))
            result = True
      diagram.filter_flags = flags
      return result
   elif isinstance(fltr, dict):
      flags = []
      result = False
      for key, predicate in list(fltr.items()):
         if predicate(diagram):
            flags.append(key)
            result = True
      diagram.filter_flags = flags
      return result
   else:
      if fltr(diagram):
         diagram.filter_flags = [""]
         return True


def analyze_higher_loop_diagram(diagram, zero, fltr):
   diagram.substituteZero(zero)

   if isinstance(fltr, list):
      result = False
      flags = []
      for key, predicate in enumerate(fltr):
         if predicate(diagram):
            flags.append(str(key))
            result = True
      diagram.filter_flags = flags
      return result
   elif isinstance(fltr, dict):
      flags = []
      result = False
      for key, predicate in list(fltr.items()):
         if predicate(diagram):
            flags.append(key)
            result = True
      diagram.filter_flags = flags
      return result
   else:
      if fltr(diagram):
         diagram.filter_flags = [""]
         return True


def replace_zeroes(objects, zeroes):
  
  if type(objects)==type(dict()):
    for key in list(objects.keys()):
       if type(objects[key])==type(dict()) or type(objects[key])==type(list()):
         replace_zeroes(objects[key],zeroes)
       else:
         if objects[key] in zeroes:
           objects[key]=0
  elif type(objects)==type(list()):
     for index, element in enumerate(objects):
       if type(element)==type(list()) or type(element)==type(dict()):
         replace_zeroes(element,zeroes)
       else:
         if objects[index] in zeroes:
           objects[index]=0
