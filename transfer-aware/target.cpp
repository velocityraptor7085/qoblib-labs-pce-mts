// Isolated experiment: reuse the frozen spin, incremental flip, scoring and reflection code.
#include "../mts.cpp"
#include <iostream>

namespace {
// Best target energy after zero, one or two donor flips. p and q are zero-based.
// Edits are virtual: the move only flips sites in the odd donor.
int objective(const Neighborhood &h, bool extend, int p=-1, int q=-1) {
    const int m=h.n;
    static constexpr Spins zero{};
    const auto &dp = p<0 ? zero : h.d[p];
    const auto &dq = q<0 ? zero : h.d[q];
    Spins s=h.s;
    if (p>=0) s[p]*=-1;
    if (q>=0) s[q]*=-1;
    const int correction = q<0 ? 0 : 4*h.s[p]*h.s[q];
    int e=0, left=0, right=0;
    // Extension uses s[k-1], s[m-k]; deletion uses s[k], s[m-1-k].
    const int off = extend ? 1 : 0;
    for (int k=1;k<m;++k) {
        const int c=h.c[k]+dp[k]+dq[k]+(k==q-p ? correction : 0);
        e+=c*c;
        left+=c*s[k-off];
        right+=c*s[m-1-k+off];
    }
    if (extend) return e+m-2*std::max(std::abs(left),std::abs(right));
    return e+m-1-2*std::max(s[0]*left,s[m-1]*right);
}

// Slow independent oracle used in self-tests and to validate each recorded incumbent.
int enumerate_edits(const Spins &s, int m, bool extend) {
    Spins x=s;
    if (!extend) {
        std::copy(s.begin()+1,s.begin()+m,x.begin());
        return std::min(score(s,m-1),score(x,m-1));
    }
    int result=1000000;
    for (int sign : {-1,1}) {
        x=s; x[m]=sign;
        result=std::min(result,score(x,m+1));
        std::copy_n(s.begin(),m,x.begin()+1); x[0]=sign;
        result=std::min(result,score(x,m+1));
    }
    return result;
}

// In passive mode every decision must replicate Search in ../mts.cpp. Only the
// observer differs: the donor giving the best endpoint edit need not minimize E.
struct TargetSearch {
    int m;
    bool extend, guided;
    std::mt19937_64 rng;
    double *times;
    int *values;
    int capacity;
    int count=0;
    Member best_key{}, best_target{};
    Clock::time_point start=Clock::now();
    int draw(int n) { return std::uniform_int_distribution<int>(0,n-1)(rng); }
    int lower_bound() const { return (guided ? m+(extend ? 1 : -1) : m)/2; }
    void observe(const Neighborhood &h, int key) {
        if (key<best_key.energy) best_key={h.s,key};
        int cost=guided ? key : objective(h,extend);
        if (cost>=best_target.energy) return;
        if (count>=capacity || cost!=enumerate_edits(h.s,m,extend))
            throw std::logic_error("target or trace mismatch");
        best_target={h.s,cost};
        times[count]=std::chrono::duration<double>(Clock::now()-start).count();
        values[count++]=cost;
    }
    Member evaluate(const Spins &s, bool skew, bool walk) {
        Neighborhood h(m,s);
        int key=guided ? objective(h,extend) : score(s,m);
        observe(h,key);
        Member best{s,key};
        if (!walk) return best;
        int dim=skew ? m/2 : m;
        Spins tabu{};
        int steps=std::max(12,dim/2)+draw(std::max(12,dim));
        for (int it=1;it<=steps && best_key.energy>lower_bound();++it) {
            int low=1000000, move=-1, ties=0;
            for (int p=0;p<dim;++p) {
                int next=guided ? objective(h,extend,p,skew ? m-1-p : -1) : key+h.delta(p,skew);
                if (tabu[p]>it && next>=best.energy) continue;
                if (next<low) { low=next; move=p; ties=1; }
                else if (next==low && draw(++ties)==0) move=p;
            }
            if (move<0) break;
            h.flip(move);
            if (skew) h.flip(m-1-move);
            tabu[move]=it+std::min(dim,std::max(2,dim/10)+draw(5));
            key=low;
            observe(h,key);
            if (key<best.energy) best={h.s,key};
        }
        return best;
    }
    void solve(const int *seeds, int generations) {
        std::array<Member,POP> general{}, restricted{};
        for (int i=0;i<POP;++i) {
            Spins s{};
            std::copy_n(seeds+i*m,m,s.begin());
            general[i]=evaluate(s,false,false);
            reflect(s,m/2);
            restricted[i]=evaluate(s,true,false);
        }
        for (int g=0;g<generations && best_key.energy>lower_bound();++g) {
            bool skew=g%2==1;
            auto &pop=skew ? restricted : general;
            int dim=skew ? m/2 : m;
            auto parent=[&]() -> const Member& {
                const auto &a=pop[draw(POP)], &b=pop[draw(POP)];
                return a.energy<b.energy ? a : b;
            };
            Spins s{};
            if (g<2*POP) s=pop[g/2].s;
            else if (draw(8)==0) {
                for (int i=0;i<m;++i) s[i]=2*draw(2)-1;
            } else {
                s=parent().s;
                const auto &other=parent();
                if (dim>1 && draw(10)!=0) {
                    int cut=1+draw(dim-1);
                    std::copy(other.s.begin()+cut,other.s.begin()+dim,s.begin()+cut);
                }
                for (int i=0;i<dim;++i) if (draw(dim)==0) s[i]*=-1;
            }
            if (skew) reflect(s,m/2);
            Member child=evaluate(s,skew,true);
            auto insert=[&](auto &pool) {
                for (const auto &x : pool) if (x.s==child.s) return;
                int a=draw(POP), b=draw(POP);
                pool[pool[a].energy>pool[b].energy ? a : b]=child;
            };
            insert(pop);
            if (skew) insert(general);
        }
    }
};
}

extern "C" int donor_search(int m,const int *initial,int generations,unsigned long long seed,
                            int extend,int guided,int *out,double *times,int *values,int capacity) {
    if (m<3 || m>=MAX_N || m%2==0 || generations<1) return -1;
    try {
        TargetSearch search{m,extend!=0,guided!=0,std::mt19937_64(seed),times,values,capacity};
        search.solve(initial,generations);
        std::copy_n(search.best_target.s.begin(),m,out);
        std::copy_n(search.best_key.s.begin(),m,out+m);
        return search.count;
    } catch (...) { return -1; }
}

#ifdef TEST_TARGET
int main() {
    std::mt19937_64 rng(316);
    int tests=0;
    for (int m=3;m<=99;m+=2) for (bool extend : {false,true}) for (bool skew : {false,true}) {
        Spins s{};
        for (int i=0;i<m;++i) s[i]=rng()%2 ? 1 : -1;
        if (skew) reflect(s,m/2);
        Neighborhood h(m,s);
        for (int j=0;j<80;++j) {
            if (objective(h,extend)!=enumerate_edits(h.s,m,extend)) return 1;
            int p=rng()%(skew ? m/2 : m), q=skew ? m-1-p : -1;
            int projected=objective(h,extend,p,q);
            h.flip(p); if (skew) h.flip(q);
            if (projected!=enumerate_edits(h.s,m,extend)) return 2;
            tests+=2;
        }
    }
    std::cout << tests << " exact transfer checks passed\n";
}
#endif
