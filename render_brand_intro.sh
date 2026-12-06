#!/usr/bin/env bash
set -euo pipefail
out=${1:-science-lab-intro.mp4}
font=/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc
regular=/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
ffmpeg -hide_banner -loglevel error -y -f lavfi -i 'color=c=0x0B1726:s=1920x1080:r=24:d=3' -f lavfi -i 'anullsrc=r=48000:cl=mono' -vf "drawbox=x=894:y=260:w=132:h=5:color=0x74D9D2:t=fill,drawtext=fontfile=${regular}:text='S C I E N C E   L A B':fontsize=40:fontcolor=0xA7DAD8:x=(w-tw)/2:y=300,drawtext=fontfile=${font}:text='Connect. Discover.':fontsize=116:fontcolor=0xF4F7FA:x=(w-tw)/2:y=415,drawtext=fontfile=${regular}:text='知を掛け合わせ、未知を切り拓く。':fontsize=54:fontcolor=0xE1EBF1:x=(w-tw)/2:y=590,drawtext=fontfile=${regular}:text='HUMAN × AI × SCIENCE':fontsize=32:fontcolor=0xA7DAD8:x=(w-tw)/2:y=795,fade=t=in:st=0:d=0.20,fade=t=out:st=2.80:d=0.20,format=yuv420p" -c:v libx264 -preset fast -crf 18 -c:a aac -b:a 96k -t 3 -movflags +faststart "$out"
