#!/bin/sh
# Cut Iosevka's four files to the characters that documentation uses.
# Usage: cut_iosevka.sh <folder with Iosevka's TTF files, release 34.9.2> <new folder>
# Iosevka's licence allows that, since it reserves no font name. Each file keeps all its names, because one of them is
# the licence, which every copy has to carry.
set -eu
mkdir "$2"
for weight in Regular Italic SemiBold Bold; do
    pyftsubset "$1/Iosevka-$weight.ttf" --output-file="$2/Iosevka-$weight.ttf" --name-IDs='*' \
        --layout-features="kern,mark,mkmk,ccmp,locl,tnum,zero" \
        --unicodes="U+0020-024F,U+02B0-036F,U+0370-03FF,U+1E00-1EFF,U+2000-2070,U+2074-209F,U+20A0-20BF,U+2100-214F,U+2190-21FF,U+2200-22FF,U+2300-23FF,U+2500-25FF,U+2713,U+2717,U+27E8,U+27E9"
done
