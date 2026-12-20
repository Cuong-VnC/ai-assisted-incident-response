// Extra prospective counts for v1.2. The caller advances the old edges after this pass.
namespace relations {
struct Flags {bool kerb,unknown,fail,domain,interactive,service;};
vector<Flags> flags;
void remember(char** f) {
    flags.push_back({!strcmp(f[4],"Kerberos"), *f[4]=='?', *f[7]=='F',
        strstr(f[0],"@DOM")!=nullptr, !strcmp(f[5],"RemoteInteractive"),
        !strcmp(f[6],"TGT")});
}
struct Profile {
    U users=0, guests=0, logins=0, absent=0, first=0, visits=0;
};
struct Account {U n=0,last=0,src=0,guest=0;};
struct Row {
    U network_ok=0, ntlm_login=0, kerb=0, unknown=0, fail=0, domain=0, interactive=0, tgt=0;
    U guest=0, guest_login=0, guest_rare=0, guest_new_dst=0, guest_switch=0, guest_familiar_dst=0;
    U elsewhere=0, switched=0, same_hour=0, new_for_active=0, little_history=0, unusual_peer=0;
    U foreign_login=0, guest_net_ok=0, guest_ntlm=0, guest_fail=0, novel_link_login=0, paired=0;
    U share_guest=0, share_absent=0, share_login=0, share_user=0, max_affinity=0, age=0;
};
static_assert(sizeof(Row)==32*sizeof(U),"relation layout");
Profile profiles[HOSTS];
Account accounts12[HOSTS];
Row rows[HOSTS];
vector<U> owners;
unordered_map<K,U> guest_users;
using Edges=unordered_map<K,Edge>;
U fraction(U x,U n){return U(1000.0*x/(n+4.0));}
void write_window(const vector<Event>& events,U now,FILE* out,Edges& src,Edges& dst,Edges& link,Edges& local) {
    if(events.size()!=flags.size())throw runtime_error("flag alignment");
    vector<U> ids;
    for(size_t i=0;i<events.size();++i){
        const auto &r=events[i]; const auto &f=flags[i];
        U u=r.u,h=r.h,t=r.d;
        if(u>=HOSTS)throw runtime_error("account overflow");
        if(h==t)continue;
        auto& v=rows[h];auto& a=accounts12[u];auto& p=profiles[h];
        if(owners.size()<=h)owners.resize(h+1);
        if(owners[h]!=now+1){owners[h]=now+1;ids.push_back(h);}
        U s=src[pairkey(u,h)].count,d=dst[pairkey(u,t)].count,c=link[pairkey(h,t)].count;
        bool absent=!local.count(pairkey(u,h)), other=a.n&&a.src!=h;
        bool guest=absent&&a.n>=3;
        v.network_ok+=r.network&&r.ok;v.ntlm_login+=r.login&&r.ntlm;
        v.kerb+=f.kerb;v.unknown+=f.unknown;v.fail+=f.fail;v.domain+=f.domain;
        v.interactive+=f.interactive;v.tgt+=f.service;
        v.guest+=guest;v.guest_login+=guest&&r.login;v.guest_rare+=guest&&s<=2;
        v.guest_new_dst+=guest&&!d;v.guest_switch+=guest&&other;
        v.guest_familiar_dst+=guest&&d&&!s;
        v.elsewhere+=local.count(pairkey(u,t))&&absent;
        v.switched+=other;v.same_hour+=other&&now-a.last<=12;
        v.new_for_active+=!s&&a.n>=10;v.little_history+=a.n<3;
        v.unusual_peer+=!c&&d&&s;
        v.foreign_login+=other&&r.login;v.guest_net_ok+=guest&&r.network&&r.ok;
        v.guest_ntlm+=guest&&r.ntlm;v.guest_fail+=guest&&f.fail;
        v.novel_link_login+=r.login&&!c;v.paired+=s&&d;
        v.share_guest=fraction(p.guests,p.users);
        v.share_absent=fraction(p.absent,p.visits);v.share_login=fraction(p.logins,p.visits);
        v.share_user=max(v.share_user,fraction(a.guest,a.n));
        v.max_affinity=max(v.max_affinity,fraction(s,a.n));
        v.age=p.visits?min(288u,now-p.first):0;
    }
    for(U h:ids) {
        U head[]={now,h};
        if(fwrite(head,sizeof(head),1,out)!=1||fwrite(&rows[h],sizeof(Row),1,out)!=1)
            throw runtime_error("relation output");
        rows[h]=Row{};
    }
    for(const auto &r:events){
        if(r.h==r.d)continue;
        auto& p=profiles[r.h];auto& a=accounts12[r.u];
        auto key=pairkey(r.u,r.h);
        bool absent=!local.count(key);
        if(!p.visits)p.first=now;
        if(!guest_users.count(key)){
            guest_users.emplace(key,now);
            ++p.users;p.guests+=absent&&a.n>=3;
        }
        p.absent+=absent;++p.visits;p.logins+=r.login;
    }
    for(const auto &r:events){
        if(r.h==r.d)continue;
        auto& a=accounts12[r.u];
        bool absent=!local.count(pairkey(r.u,r.h));
        a.last=now;a.src=r.h;a.guest+=absent;++a.n;
    }
    flags.clear();
}
}
