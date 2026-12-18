// LABS memetic tabu refinement. This file has no access to the reference table.
#include <algorithm>
#include <array>
#include <chrono>
#include <random>
#include <stdexcept>

namespace {
constexpr int MAX_N = 100, POP = 20;
using Spins = std::array<int, MAX_N>;
using Clock = std::chrono::steady_clock;
struct Member {
    Spins s{};
    int energy = 1000000;
};
int score(const Spins &s, int n) {
    int e = 0;
    for (int k = 1; k < n; ++k) {
        int c = 0;
        for (int i = k; i < n; ++i) c += s[i]*s[i-k];
        e += c*c;
    }
    return e;
}
void reflect(Spins &s, int m) {
    // Global negation leaves all correlations unchanged. Fix the center to +1.
    if (s[m] < 0) for (int i=0; i<=m; ++i) s[i] *= -1;
    for (int t=1; t<=m; ++t) s[m+t] = (t%2 ? -1 : 1)*s[m-t];
}

// c[k] is the current correlation; d[p][k] its change under a flip at p.
struct Neighborhood {
    int n;
    Spins s, c{};
    std::array<Spins, MAX_N> d{};
    Neighborhood(int length, const Spins &start) : n(length), s(start) {
        for (int p=0; p<n; ++p) for (int q=p+1; q<n; ++q) {
            int x = s[p]*s[q];
            c[q-p] += x;
            d[p][q-p] -= 2*x;
            d[q][q-p] -= 2*x;
        }
    }
    int delta(int p, bool skew) const {
        int v = 0;
        if (!skew) {
            for (int k=1; k<n; ++k) v += d[p][k]*(2*c[k]+d[p][k]);
        } else {
            // Both endpoints flip: their mutual product does not change.
            int q = n-1-p;
            for (int k=2; k<n; k+=2) {
                int dc = d[p][k]+d[q][k]+(k==q-p ? 4*s[p]*s[q] : 0);
                v += dc*(2*c[k]+dc); // odd lags vanish under skew symmetry
            }
        }
        return v;
    }
    void flip(int p) {
        for (int k=1; k<n; ++k) { c[k] += d[p][k]; d[p][k] *= -1; }
        for (int j=0; j<n; ++j) if (j!=p) d[j][std::abs(j-p)] += 4*s[p]*s[j];
        s[p] *= -1;
    }
};

struct Search {
    int n;
    std::mt19937_64 rng;
    double *seconds;
    int *energies;
    int capacity;
    int count = 0;
    Member best{};
    Clock::time_point start = Clock::now();
    int draw(int top) { return std::uniform_int_distribution<int>(0,top-1)(rng); }
    void record(const Member &v) {
        if (v.energy >= best.energy) return;
        if (score(v.s,n) != v.energy || count>=capacity) throw std::logic_error("invalid trace");
        best = v;
        seconds[count] = std::chrono::duration<double>(Clock::now()-start).count();
        energies[count++] = v.energy;
    }
    Member improve(Member child, bool skew) {
        const int dim = skew ? n/2 : n;
        Neighborhood h(n, child.s);
        int energy = child.energy;
        Spins tabu{};
        const int steps = std::max(12,dim/2) + draw(std::max(12,dim));
        for (int it=1; it<=steps && best.energy>n/2; ++it) {
            int low=1000000, move=-1, ties=0;
            for (int p=0; p<dim; ++p) {
                int next = energy+h.delta(p,skew);
                if (tabu[p]>it && next>=child.energy) continue;
                if (next<low) { low=next; move=p; ties=1; }
                else if (next==low && draw(++ties)==0) move=p;
            }
            if (move<0) break;
            h.flip(move);
            if (skew) h.flip(n-1-move);
            tabu[move] = it + std::min(dim, std::max(2,dim/10)+draw(5));
            energy=low;
            if (energy<child.energy) { child={h.s,energy}; record(child); }
        }
        return child;
    }
    void solve(const int *initial, int generations, bool mixed) {
        std::array<Member, POP> main{}, restricted{};
        for (int i=0;i<POP;++i) {
            std::copy_n(initial+i*n,n,main[i].s.begin());
            main[i].energy = score(main[i].s,n);
            record(main[i]);
            if (mixed) {
                restricted[i]=main[i]; reflect(restricted[i].s,n/2);
                restricted[i].energy=score(restricted[i].s,n); record(restricted[i]);
            }
        }
        // n/2 is an analytic lower bound from C_k = (n-k) mod 2.
        for (int g=0; g<generations && best.energy>n/2; ++g) {
            bool skew = mixed && g%2==1;
            auto &pop = skew ? restricted : main;
            int dim = skew ? n/2 : n;
            auto parent = [&]() -> const Member& {
                const auto &a=pop[draw(POP)], &b=pop[draw(POP)];
                return a.energy < b.energy ? a : b;
            };
            Member child;
            if (g<2*POP) child=pop[mixed ? g/2 : g%POP];
            else if (draw(8)==0) {
                for (int i=0; i<n; ++i) child.s[i]=2*draw(2)-1;
            } else {
                child = parent();
                const auto &other=parent();
                if (dim>1 && draw(10)!=0) {
                    int cut=1+draw(dim-1);
                    std::copy(other.s.begin()+cut,other.s.begin()+dim,child.s.begin()+cut);
                }
                for (int i=0; i<dim; ++i) if (draw(dim)==0) child.s[i]*=-1;
            }
            if (skew) reflect(child.s,n/2);
            child.energy=score(child.s,n); record(child);
            child=improve(child,skew);
            auto insert=[&](auto &pool) {
                for (const auto &x : pool) if (x.s==child.s) return;
                int a=draw(POP), b=draw(POP);
                pool[pool[a].energy>pool[b].energy ? a : b]=child;
            };
            insert(pop);
            if (skew) insert(main); // open the basin to unrestricted moves
        }
    }
};
}

extern "C" int labs_search(int n, const int *population, int generations,
                           unsigned long long seed, int mixed, int *out,
                           double *times, int *energies, int capacity) {
    if (n<2 || n>MAX_N || generations<1 || (mixed && n%2==0)) return -1;
    try {
        Search run{n, std::mt19937_64(seed),times,energies,capacity};
        run.solve(population,generations,mixed);
        std::copy_n(run.best.s.begin(),n,out);
        return run.count;
    } catch (...) { return -1; }
}

#ifdef SELF_TEST
int main() {
    std::mt19937_64 rng(71);
    for(int n=2;n<=MAX_N;++n) for (int skew=0;skew<=(n%2);++skew) {
        Spins s{};
        for(int j=0;j<n;++j) s[j]=(rng()%2 ? 1:-1);
        if(skew) reflect(s,n/2);
        Neighborhood h(n,s);
        for(int step=0;step<100;++step) {
            int p=rng()%(skew ? n/2:n);
            int expected=score(h.s,n)+h.delta(p,skew);
            h.flip(p);
            if(skew) h.flip(n-1-p);
            if(score(h.s,n)!=expected) return 1;
        }
    }
}
#endif
