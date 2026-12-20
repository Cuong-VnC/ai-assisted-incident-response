PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY,run_ref TEXT NOT NULL,synthetic INTEGER NOT NULL,imported_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS artifacts(batch TEXT REFERENCES batches,kind TEXT,digest TEXT,PRIMARY KEY(batch,kind,digest));
CREATE TABLE IF NOT EXISTS events(
 batch TEXT REFERENCES batches,ref TEXT,seq INTEGER,tick INTEGER,stamp TEXT,host TEXT,actor TEXT,session TEXT,channel TEXT,provider TEXT,code INTEGER,record TEXT,task TEXT,description TEXT,
 PRIMARY KEY(batch,ref),UNIQUE(batch,seq));
CREATE INDEX IF NOT EXISTS timeline ON events(batch,host,actor,session,tick);
CREATE TABLE IF NOT EXISTS alerts(batch TEXT REFERENCES batches,ref TEXT,rule TEXT,title TEXT,level INTEGER,tick INTEGER,techniques TEXT,
 PRIMARY KEY(batch,ref));
CREATE TABLE IF NOT EXISTS alert_events(batch TEXT,alert TEXT,event TEXT,PRIMARY KEY(batch,alert,event),
 FOREIGN KEY(batch,alert) REFERENCES alerts,FOREIGN KEY(batch,event) REFERENCES events);
CREATE TABLE IF NOT EXISTS analyses(id TEXT PRIMARY KEY,batch TEXT REFERENCES batches,policy TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(id,batch));
CREATE TABLE IF NOT EXISTS enrichments(analysis TEXT PRIMARY KEY REFERENCES analyses, mode TEXT,scope TEXT,policy TEXT,generated TEXT,run_ref TEXT);
CREATE TABLE IF NOT EXISTS assessments(analysis TEXT,batch TEXT,alert TEXT,score INTEGER CHECK(score BETWEEN 0 AND 100),
 state TEXT,coverage TEXT,priority INTEGER,reasons TEXT,PRIMARY KEY(analysis,alert),
 FOREIGN KEY(analysis,batch) REFERENCES analyses(id,batch),FOREIGN KEY(batch,alert) REFERENCES alerts);
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY,analysis TEXT,batch TEXT,priority INTEGER CHECK(priority BETWEEN 0 AND 4),status TEXT DEFAULT 'Mới',revision INTEGER DEFAULT 1,version INTEGER DEFAULT 1,owner TEXT DEFAULT '',disposition TEXT DEFAULT '',reason TEXT DEFAULT '',followup TEXT DEFAULT '',updated TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(id,analysis,batch),FOREIGN KEY(analysis,batch) REFERENCES analyses(id,batch));
CREATE INDEX IF NOT EXISTS queue ON cases(analysis,status,priority);
CREATE TABLE IF NOT EXISTS case_alerts(analysis TEXT,batch TEXT,cid INTEGER,alert TEXT,PRIMARY KEY(analysis,alert), FOREIGN KEY(cid,analysis,batch) REFERENCES cases(id,analysis,batch), FOREIGN KEY(batch,alert) REFERENCES alerts);
CREATE TABLE IF NOT EXISTS case_events(cid INTEGER,analysis TEXT,batch TEXT,revision INTEGER,event TEXT,role TEXT,
 PRIMARY KEY(cid,revision,event),FOREIGN KEY(cid,analysis,batch) REFERENCES cases(id,analysis,batch),FOREIGN KEY(batch,event) REFERENCES events);
CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY,cid INTEGER REFERENCES cases,revision INTEGER,kind TEXT,body TEXT,author TEXT,state TEXT,package TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(id,cid,revision));
CREATE TABLE IF NOT EXISTS finding_events(fid INTEGER,cid INTEGER,revision INTEGER,event TEXT,PRIMARY KEY(fid,event),
 FOREIGN KEY(fid,cid,revision) REFERENCES findings(id,cid,revision),FOREIGN KEY(cid,revision,event) REFERENCES case_events(cid,revision,event));
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY,cid INTEGER REFERENCES cases,revision INTEGER,actor TEXT,action TEXT,reason TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS exports(cid INTEGER REFERENCES cases,revision INTEGER,digest TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(cid,revision,digest));
CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,title TEXT,source TEXT);
CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY,dataset TEXT REFERENCES datasets,config TEXT);
CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,model TEXT REFERENCES models,threshold REAL,metrics TEXT);
CREATE TABLE IF NOT EXISTS windows(id TEXT PRIMARY KEY,dataset TEXT REFERENCES datasets,day INTEGER,host INTEGER,bucket INTEGER,features TEXT);
CREATE TABLE IF NOT EXISTS labels(window TEXT PRIMARY KEY REFERENCES windows,known INTEGER);
CREATE TABLE IF NOT EXISTS predictions(experiment TEXT REFERENCES experiments,window TEXT REFERENCES windows,method TEXT,decision INTEGER,score REAL,PRIMARY KEY(experiment,window,method));
