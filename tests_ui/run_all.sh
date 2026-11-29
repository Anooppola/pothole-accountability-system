#!/bin/zsh
# Runs both browser test suites, each on a fresh test database, against a test server on :8010.
T=${TMPDIR:-/tmp}/roadwatch-uitest
P=~/Desktop/pothole-accountability-system
cd $P
for suite in ${=SUITES:-features complaints_workflow duplicates}; do
  rm -rf $T/data $T/shots && mkdir -p $T/data $T/shots
  POTHOLE_DATA_DIR=$T/data .venv/bin/python -c "
from api import auth, main
from src import db
main.init_all()
auth.create_staff('ENG-T','Test Engineer','engineer','engineer-pass')
auth.create_staff('CTR-T','Test Contractor','contractor','contractor-pass')
auth.create_staff('CTR-U','Other Contractor','contractor','contractor-pass')
auth.create_staff('SEN-T','Test Senior','senior','senior-pass')
if '$suite' == 'features':
    vid = db.create_video('survey.mp4','survey.mp4'); db.update_video(vid, status='done', pothole_count=2)
    with db.connect() as c:
        c.executemany('INSERT INTO video_gps (video_id,t_s,latitude,longitude) VALUES (?,?,?,?)', [(vid,0,12.9200,77.5850),(vid,60,12.9290,77.5850)])
    db.insert_pothole({'video_id':vid,'score':0.72,'severity':'Critical','priority':'P1 Urgent','latitude':12.9230,'longitude':77.5850,'area_m2':0.9})
    db.insert_pothole({'video_id':vid,'score':0.45,'severity':'Moderate','priority':'P2 Soon','latitude':12.9260,'longitude':77.5850,'area_m2':0.4})
"
  POTHOLE_DATA_DIR=$T/data .venv/bin/uvicorn api.main:app --port 8010 > $T/server.log 2>&1 &
  SRV=$!
  sleep 3
  echo "===== $suite"
  (cd $T && $P/.venv/bin/python -I $P/tests_ui/$suite.py $T $T/data 2>&1 | tail -30)
  kill $SRV; sleep 1
  [ "$suite" = "features" ] && cp -r $T/shots $T/shots_features
done
