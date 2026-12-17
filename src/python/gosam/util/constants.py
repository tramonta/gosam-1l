# vim: ts=3:sw=3:expandtab
import gosam.installation

PATTERN_DIAGRAMS_LO = "diagrams-0"
PATTERN_DIAGRAMS_CT = "diagrams-ct"
PATTERN_DIAGRAMS_NLO_VIRT = "diagrams-1"
PATTERN_DIAGRAMS_HIGHER_VIRT = "diagrams-%s"

PATTERN_PYXO_LO = "pyxotree"
PATTERN_PYXO_CT = "pyxoct"
PATTERN_PYXO_NLO_VIRT = "pyxovirt"
PATTERN_PYXO_HIGHER_VIRT = "pyxo%svirt"

PATTERN_TOPOLOPY_LO = "topotree"
PATTERN_TOPOLOPY_CT = "topoct"
PATTERN_TOPOLOPY_VIRT = "topovirt"
PATTERN_TOPOLOPY_HIGHER_VIRT = "topo%svirt"

PATTERN_DOTSTY_HIGHER_VIRT = "dot%svirt"

AUTHORS = {
      "Mauro Chiesa": ["mauro.chiesa@physik.uni-wuerzburg.de"],
      "Renato Maria Prisco": ["renato.prisco@mpp.mpg.de"],
      "Francesco Tramontano": ["Francesco.Tramontano@cern.ch"]
}

FORMER_AUTHORS = {
      "Gavin Cullen": ["gavin.cullen@desy.de"],
      "Hans van Deurzen": ["hdeurzen@mpp.mpg.de"],
      "Nicolas Greiner": ["greiner@mpp.mpg.de"],
      "Gudrun Heinrich": ["gudrun@mpp.mpg.de"],
      "Stephan Jahn": ["sjahn@mpp.mpg.de"],
      "Gionata Luisoni": ["luisonig@mpp.mpg.de"],
      "Pierpaolo Mastrolia": ["Pierpaolo.Mastrolia@cern.ch"],
      "Edoardo Mirabella": ["mirabell@mpp.mpg.de"],
      "Giovanni Ossola": ["gossola@citytech.cuny.edu"],
      "Tiziano Peraro": ["peraro@mpp.mpg.de"],
      "Joscha Reichel": ["joscha@mpp.mpg.de"],
      "Thomas Reiter": ["reiterth@mpp.mpg.de"],
      "Johannes Schlenk": ["jschlenk@mpp.mpg.de"],
      "Johann Felix von Soden-Fraunhofen": ["jfsoden@mpp.mpg.de"]
}


LICENSE = [
"",
"  This program is free software: you can redistribute it and/or modify",
"  it under the terms of the GNU General Public License either",
"  version 3, or (at your option) any later version.",
"",
"  Scientific publications prepared using the present version of",
"  GoSam or any modified version of it or any code linking to GoSam",
"  or parts of it should make a clear reference to the publications:",
"",
"      M. Chiesa, N. Greiner and F. Tramontano,",
"      ``Automation of electroweak corrections for LHC processes'',",
"      J. Phys. G 43 (2016) 1, 013002",
"      [arXiv:1507.08579 [hep-ph]].",
"",
"      G. Cullen et al.,",
"      ``GoSam-2.0: a tool for automated one-loop calculations",
"                        within the Standard Model and Beyond'',",
"      Eur. Phys. J. C 74 (2014) 8, 3001",
"      [arXiv:1404.7096 [hep-ph]].",
"",
"      G. Cullen et al.,",
"      ``Automated One-Loop Calculations with GoSam'',",
"      Eur. Phys. J. C 72 (2012) 1889",
"      [arXiv:1111.2034 [hep-ph]]."
]

SCATTER_ASCIIART = [
   r'             \         . . . .   ',
   r'              \       . . .      ',
   r'               \     . .         ',
   r'                \   .            ',
   r'                 * *             ',
   r'     ====>>==== * * * ====<<==== ',
   r'                 * *             ',
   r'                .   \            ',
   r'             . .     \           ',
   r'          . . .       \          ',
   r'       . . . .         \         ']

GOSAM_ASCIIART = [
            r'   /==#==\   ',
            r'   | . . |   ',
            r' >-+ ~~~ +-< ',
            r'   |     |   ',
            r'  <__/~\__>  '
      ]

serifcap_asciiart = [
   r'  __   __   ___   __   __  __ ',
   r' / _) /  \ / __) (  ) (  \/  )',
   r'( (/\( () )\__ \ /__\  )    ( ',
   r' \__/ \__/ (___/(_)(_)(_/\/\_)']




ASCIIART = serifcap_asciiart

CLINES = [
            'GoSam',
            'An Automated One-Loop',
            'Matrix Element Generator',
            'Version %s Rev: %s' %
              ( ".".join(map(str,gosam.installation.GOSAM_VERSION)),
                gosam.installation.GOSAM_REVISION),
            '',
            '(c) The GoSam Collaboration 2011-2016',
            ''
      ]

MODEL_LOCAL = "model"

GOSAM_DIR_FILE_NAME = ".gosam.dir"
