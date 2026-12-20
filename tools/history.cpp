// Read the sorted LANL stream. No label or prediction input, no account output.
// Features are computed against completed windows only, then history advances.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>
#include <stdexcept>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
using namespace std;
using U=uint32_t;
using K=uint64_t;
const U HOSTS=100000, DAY=288, LIMIT=30*DAY;
// y is always a checked host number below HOSTS. Keep both components
// in the low word too, for 32-bit standard library implementations.
K pairkey(U x,U y){return K(x)*HOSTS+y;}
struct Edge{U count=0,last=0,first=0;};
struct Node{U degree=0,total=0,last=0;};
struct Event{U u,h,d;bool ok,login,network,ntlm,ticket,different;};
#ifdef CONTEXT12
#include "relations.hpp"
#endif
struct Window{
    U n=0,success=0,logins=0,net=0,ntlm=0,ticket=0,diff=0;
    U new_source=0,new_target=0,new_link=0,new_all=0,novel_success=0;
    U rare_source=0,young_source=0,young_target=0,src_fan=0,user_fan=0;
    U prev_host=0,prev_user=0,prev_pair=0,peer_pop=0;
    U unfamiliar=0,unusual_login=0,successful_new_target=0,local_missing=0;
    U min_pair=0,min_dest=0,recent_net=0,recent_targets=0,cold=0;
};
static_assert(sizeof(Window)==30*sizeof(U),"window layout");
unordered_map<string,U> accounts;
unordered_map<K,Edge> sources,targets,links,local;
unordered_map<U,Node> users;
Node hosts[HOSTS],destinations[HOSTS];
Window wins[HOSTS];
vector<Event> pending;
vector<U> active;
struct Recent{U t,n,newlinks;};
vector<Recent> recent[HOSTS];
U bucket=0,day=0;
K lines=0,remote=0;
FILE* out=nullptr;
U num(const char* p){
    U n=0;
    while(*p>='0'&&*p<='9')n=n*10+*p++-'0';
    return *p?0:n;
}
void update(Edge& e,U b){
    if(!e.count)e.first=b;
    if(!e.count||e.last!=b)++e.count;
    e.last=b;
}
void flush(){
    if(pending.empty())return;
    U d=bucket/DAY+1;
    if(d!=day){
        if(out && fclose(out))throw runtime_error("disk");
        char name[32];sprintf(name,"hist%02u.bin",d);
        out=fopen(name,"wb");if(!out)throw runtime_error("open");
        day=d;fprintf(stderr,"day %u | %llu rows\n",day,(unsigned long long)lines);fflush(stderr);
    }
#ifdef CONTEXT12
    relations::write_window(pending, bucket, out, sources, targets, links, local);
#endif
    for(auto &r:pending){
        if(r.d==r.h)continue;
        U u=r.u,h=r.h,t=r.d;
        auto& w=wins[h];
        auto& user=users[u];
        auto& host=hosts[h];
        auto& a=sources[pairkey(u,h)];
        auto& b=targets[pairkey(u,t)];
        auto& c=links[pairkey(h,t)];
        if(!w.n){
            active.push_back(h);
            w.min_pair=a.count;w.min_dest=b.count;
        }
        ++w.n;w.success+=r.ok;w.logins+=r.login;w.net+=r.network;w.ntlm+=r.ntlm;
        w.ticket+=r.ticket;w.diff+=r.different;
        w.new_source+=!a.count; w.new_target+=!b.count; w.new_link+=!c.count;
        w.new_all+=!a.count&&!b.count&&!c.count;
        w.novel_success+=r.ok&&!a.count&&!b.count;
        w.rare_source+=a.count<=2;
        w.young_source+=!a.count||bucket-a.first<DAY;
        w.young_target+=!b.count||bucket-b.first<DAY;
        w.src_fan=host.degree;w.user_fan=max(w.user_fan,user.degree);
        w.prev_host=host.total;w.prev_user=max(w.prev_user,user.total);
        w.prev_pair=max(w.prev_pair,a.count);
        w.peer_pop=max(w.peer_pop,destinations[t].degree);
        w.unfamiliar+=user.total>=5 && a.count<=2 && b.count<=1;
        w.unusual_login+=r.login && !b.count && (!a.count||!c.count);
        w.successful_new_target+=r.ok&&!b.count;
        w.local_missing+=local.find(pairkey(u,h))==local.end();
        w.min_pair=min(w.min_pair,a.count);w.min_dest=min(w.min_dest,b.count);
        w.cold+=!user.total;
    }
    for(U h:active){
        auto& w=wins[h];
        auto& v=recent[h];
        v.erase(remove_if(v.begin(),v.end(),[](const Recent &x){return x.t+12<bucket;}),v.end());
        for(auto& x:v){w.recent_net+=x.n;w.recent_targets+=x.newlinks;}
    }
    // A window contributes at most one count to each historical edge.
    static U new_this[HOSTS]={};
    for(auto& r:pending){
        U u=r.u,h=r.h,t=r.d;
        if(h==t){if(r.ok)update(local[pairkey(u,h)],bucket);continue;}
        auto& a=sources[pairkey(u,h)];
        auto& b=targets[pairkey(u,t)];
        auto& c=links[pairkey(h,t)];
        users[u].degree+=!b.count;
        hosts[h].degree+=!c.count;
        destinations[t].degree+=!c.count;
        new_this[h]+=!c.count;
        ++hosts[h].total;++users[u].total;
        update(a,bucket); update(b,bucket);update(c,bucket);
    }
    for(U h:active){
        auto& w=wins[h];recent[h].push_back({bucket,w.n,new_this[h]});
#ifndef CONTEXT12
        U head[]={bucket,h};
        if(fwrite(head,sizeof(head),1,out)!=1||fwrite(&w,sizeof(w),1,out)!=1)
            throw runtime_error("write");
#endif
        w=Window{};new_this[h]=0;
    }
    pending.clear();active.clear();
}
bool process(char* p){
    char* sep=strchr(p,',');if(!sep)throw runtime_error("time");
    *sep=0;U t=num(p);
    if(!t)throw runtime_error("zero timestamp");
    if(t>LIMIT*300)return false;
    ++lines;
    U b=(t-1)/300;
    if(b<bucket)throw runtime_error("out of order");
    if(b>bucket){flush();bucket=b;}
    p=sep+1;
    if(*p!='U'||p[1]<'0'||p[1]>'9')return true;
    char* f[8];f[0]=p;
    for(int j=1;j<8;j++){
        char* end=strchr(p,',');if(!end)throw runtime_error("missing column");
        *end=0;p=end+1;f[j]=p;
    }
    if(f[2][0]!='C'||f[3][0]!='C')return true;
    U h=num(f[2]+1),d=num(f[3]+1);
    if(!h||!d)return true;
    if(h>=HOSTS||d>=HOSTS)throw runtime_error("host overflow");
    auto& uid=accounts[f[0]];
    if(!uid)uid=accounts.size();
    bool login=!strcmp(f[6],"LogOn");
#ifdef CONTEXT12
    relations::remember(f);
#endif
    pending.push_back({uid,h,d,f[7][0]=='S',login,login&&!strcmp(f[5],"Network"),
        !strcmp(f[4],"NTLM"),!strcmp(f[6],"TGS"),strcmp(f[0],f[1])!=0});
    remote+=(h!=d);
    return true;
}
int main(){
#ifdef _WIN32
    _setmode(0,_O_BINARY);
#endif
    static char buffer[4*1024*1024+8192];
    size_t carry=0;
    for(;;){
        size_t n=fread(buffer+carry,1,4*1024*1024,stdin);
        if(!n){if(carry)throw runtime_error("truncated");break;}
        char *p=buffer,*end=p+carry+n;
        while(p<end){
            char* lf=(char*)memchr(p,'\n',end-p);if(!lf)break;
            *lf=0;
            if(!process(p))goto done;
            p=lf+1;
        }
        carry=end-p;if(carry>8192)throw runtime_error("long line");memmove(buffer,p,carry);
    }
done:
    flush();
    if(!out||fclose(out))return 3;
    fprintf(stderr,"rows %llu remote %llu users %u\n",(unsigned long long)lines,(unsigned long long)remote,(unsigned)accounts.size());
    return bucket==LIMIT-1?0:5;
}
