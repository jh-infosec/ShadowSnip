#!/bin/bash
# Every part, in the three looks. See prepare.py.
cd "$(dirname "$0")" || exit 1
W="-2.75,2.75,-2.75,2.75"
for look in :s_ face:f_ copper:c_; do
  export LOOK=${look%%:*}; o=${look##*:}
  for p in keyn keyd keyl keyld; do python3 console.py $p 2 32 out/$o$p.png; done
  for p in casew caseb caseo sheet; do python3 console.py $p 2 24 out/$o$p.png; done
done
export LOOK=
for k in m t; do python3 console.py lamp$k 2 32 out/lamp$k.png; done
python3 console.py face 1.2 40 out/face.png
python3 console.py inner 1.2 32 out/inner.png
for look in :s_ copper:c_; do
  export LOOK=${look%%:*}; o=${look##*:}
  python3 layer.py ring 300 64 out/${o}ring.png "-1.12,1.12,-1.12,1.12"
  python3 dome.py 300 80 out/${o}dome.png
  python3 layer.py cables 200 48 out/${o}cables.png "$W"
  python3 inside.py 200 20 out/${o}inside.png "$W"
done
LOOK=copper python3 room.py room 100 32 out/c_room.png
