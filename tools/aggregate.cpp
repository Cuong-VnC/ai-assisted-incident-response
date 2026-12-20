// Offline LANL window reducer. stdin = uncompressed CSV. Counts and labels
// are separate fields. No output contains account strings or raw records.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <string>
#include <stdexcept>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
using namespace std;
using U = uint32_t;
using Key = uint64_t;
const U DAY=86400, END_DAY=30;
struct Counts {
    U total=0, ok=0, fail=0, peak=0, tagged=0, candidate=0;
    unordered_map<U,U> dest;
    unordered_set<U> users, types, failed;
};
struct Session {U start, last; bool cross;};
struct Tag {U sec, host, dest, hits; string user;};
vector<Tag> tags;
unordered_map<U,Counts> windows;
unordered_map<Key,Session> sessions;
unordered_map<string,U> user_ids, type_ids;
FILE *out=nullptr, *gaps;
U day=0, bucket=0;
Key n=0, skipped=0;
U number(const char* s) {
    U x=0;
    while(*s>='0' && *s<='9') x=x*10+*s++-'0';
    return *s?0:x;
}
U computer(const char* s){return *s=='C'?number(s+1):0;}
U intern(unordered_map<string,U>& ids,const char* s){
    if(*s=='?' || !*s) return 0;
    auto it=ids.find(s);
    if(it!=ids.end())return it->second;
    U id=ids.size()+1;
    ids.emplace(s,id);
    return id;
}
void closed(Key k,const Session &v){
    if(v.cross) fprintf(gaps,"%u,%u,%u\n",U(k>>32),v.start,v.last);
}
void flush(){
    if(windows.empty())return;
    U d=bucket/288+1;
    if(day!=d){
        if(out && fclose(out))throw runtime_error("disk");
        char file[90];sprintf(file,"day%02u.bin",d);
        out=fopen(file,"wb");if(!out)throw runtime_error("open");
        day=d;fprintf(stderr,"day %u rows %llu\n",day,(unsigned long long)n);fflush(stderr);
    }
    for(auto &kv:windows){
        auto &c=kv.second;
        U row[]={bucket,kv.first,c.total,c.ok,c.fail,U(c.dest.size()),U(c.users.size()),
                 U(c.types.size()),U(c.failed.size()),c.peak,c.tagged,c.candidate};
        if(fwrite(row,sizeof(row),1,out)!=1)throw runtime_error("write");
    }
    windows.clear();
}
void expire(U now){
    for(auto it=sessions.begin();it!=sessions.end();){
        if(it->second.last+900<=now){
            closed(it->first,it->second); it=sessions.erase(it);
        }else ++it;
    }
}
void fields(char *s,char** f,int count){
    f[0]=s;
    for(int i=1;i<count;i++){
        char* p=strchr(s,','); if(!p)throw runtime_error("invalid columns");
        *p=0; s=p+1; f[i]=s;
    }
    s[strcspn(s,"\r\n")]=0;
}
int main(){
#ifdef _WIN32
    _setmode(0,_O_BINARY);
#endif
    FILE* labels=fopen("labels.csv","r");gaps=fopen("gaps.csv","w");
    if(!labels||!gaps)return 2;
    char line[4096]; char* f[9];
    while(fgets(line,sizeof(line),labels)){
        fields(line,f,4);
        tags.push_back({number(f[0]),computer(f[2]),computer(f[3]),0,f[1]});
    }
    fclose(labels);
    vector<vector<U>> tagged(END_DAY*288);
    for(U j=0;j<tags.size();j++)tagged.at((tags[j].sec-1)/300).push_back(j);
    U prev=0;
    static char buf[1<<20]; setvbuf(stdin,buf,_IOFBF,sizeof(buf));
    while(fgets(line,sizeof(line),stdin)){
        fields(line,f,9);
        U t=number(f[0]);
        if(!t || t<prev)throw runtime_error("time order");
        if(t>END_DAY*DAY)break;
        prev=t; ++n;
        U b=(t-1)/300;
        if(b!=bucket){flush();bucket=b;if(b%6==0)expire(t);}
        U host=computer(f[3]), dst=computer(f[4]);
        if(!host){skipped++;continue;}
        auto& w=windows[host];
        ++w.total;
        U uid=intern(user_ids,f[1]), type=intern(type_ids,f[6]);
        if(uid){
            w.users.insert(uid);
            Key key=(Key(host)<<32)|uid;
            if(t<=12*DAY+900 || sessions.find(key)!=sessions.end()){
                auto &s=sessions[key];
                if(!s.last||t-s.last>=900){
                    closed(key,s);s={t,t,false};
                }else{
                    if((s.last<=8*DAY&&t>8*DAY)||(s.last<=12*DAY&&t>12*DAY))s.cross=true;
                    s.last=t;
                }
            }
        }
        if(type)w.types.insert(type);
        if(dst)w.peak=max(w.peak,++w.dest[dst]);
        if(!strcmp(f[8],"Fail")){++w.fail;if(dst)w.failed.insert(dst);}
        else if(!strcmp(f[8],"Success"))++w.ok;
        for(U j:tagged[b]){
            auto &a=tags[j];
            if(host!=a.host)continue;
            w.candidate=1;
            if(t==a.sec && dst==a.dest && a.user==f[1]){++w.tagged;++a.hits;}
        }
    }
    flush();expire(10000000);
    if(!out||fclose(out)||fclose(gaps))return 3;
    auto m=fopen("matches.csv","w");if(!m)return 4;
    for(auto &a:tags)fprintf(m,"%u,%u,%u\n",a.sec,a.host,a.hits);
    fclose(m);
    fprintf(stderr,"done %llu skipped %llu last %u\n",(unsigned long long)n,(unsigned long long)skipped,prev);
    return prev>29*DAY?0:5;
}
