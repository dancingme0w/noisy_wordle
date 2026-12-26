# Bayesian Solver for Noisy Wordle

The solver receives noisy feedback from its guess. 
No pre-calculations allowed. 
## Notation

| Symbol                                                          | Meaning                                                             |
| --------------------------------------------------------------- | ------------------------------------------------------------------- |
| $\Sigma=\{a,\ldots,z\}$, $W=\Sigma^5$                           | Alphabet and five-letter strings                                    |
| $\varnothing\ne\Omega\subseteq W$, $s^*\in\Omega$, $s\in\Omega$ | Given candidate set, hidden answer, and candidate answer            |
| $g_i\in\Omega$, $e_i\in W$, $f_i\in\{0,1,2\}^5$                 | Guess, effective secret, and feedback on turn $i$                   |
| $h_t=((g_i,f_i))_{i=1}^t$, $u=t+1$                              | Observed history and current action turn                            |
| $p\ge0$, $q\ge0$, $p+q\le1$, $K$                                | Base probabilities of one and two changes, and forced window length |

## 1. Problem

At turn $u$, choose $\operatorname{guess}(g)$ or $\operatorname{submit}(\hat s)$ with $g,\hat s\in\Omega$. Guessing appends $(g,F(e_u,g))$ to the history. Submitting terminates. Repeated guesses are allowed.

**Feedback.** For a fixed $(e,g)$, let $G=\{i:e_i=g_i\}$. Outside $G$, compare the number of copies of $g_i$ in $e$ to the number of copies in the guess through position $i$:

$$
n_i=\#\{j\notin G:e_j=g_i\},\qquad
k_i=\#\{j\le i:j\notin G,\ g_j=g_i\}.
$$

| Condition | $F(e,g)_i$ |
| --- | ---: |
| $i\in G$ | $2$ (green) |
| $i\notin G$ and $k_i\le n_i$ | $1$ (yellow) |
| Otherwise | $0$ (gray) |

**Noise.** Draw the base radii independently on $\{0,1,2\}$ with $\rho=(1-p-q,p,q)$. If the first $K$ draws are all zero, select one of those $K$ turns uniformly and replace its radius using the probabilities $\eta$ below.

| Condition | $\eta_1$ | $\eta_2$ |
| --- | ---: | ---: |
| $p+q>0$ | $p/(p+q)$ | $q/(p+q)$ |
| $p=q=0$ | $1$ | $0$ |

For the resulting radius $r_i$, draw $e_i$ uniformly from $N_{r_i}(s^*)$. These draws are independent given $s^*$ and the radius schedule.

$$
d_H(e,s)=\sum_{i=1}^{5}\mathbf 1_{\{e_i\ne s_i\}},\qquad
N_r(s)=\{e\in W:d_H(e,s)=r\},\qquad
|N_r(s)|=\binom{5}{r}25^r.
$$

**Objective.** Let $T$ be the submission turn, $T=\infty$ if there is no submission, and $C$ the failure cost. For a policy $\mu$ mapping histories to actions, the turn-based loss is

$$
\operatorname{loss}=
\begin{cases}
T,&T<C,\ \hat s=s^*,\\
C,&\text{otherwise}.
\end{cases}
\qquad
\min_\mu\frac{1}{|\Omega|}\sum_{s\in\Omega}
\mathbb E_\mu[\operatorname{loss}\mid s^*=s].
$$

## 2. Posterior

$$
\pi_0(s)=\frac{1}{|\Omega|},\qquad
\pi_t(s)=P(s^*=s\mid h_t),\qquad
A_t=\{s\in\Omega:\pi_t(s)>0\},\qquad
\mathrm{MAP}_t\in\arg\max_{s\in\Omega}\pi_t(s).
$$

**Likelihood.**

$$
\begin{aligned}
V_r(f,g,s)&=\{e\in N_r(s):F(e,g)=f\},\\
\ell_r(f,g,s)&=P(f\mid g,s,r)=\frac{|V_r(f,g,s)|}{|N_r(s)|},\\
L(f,g,s)&=\sum_{r=0}^2\rho_r\,\ell_r(f,g,s).
\end{aligned}
$$

**Forced prefix.** For $1\le t\le K$, write $p_0=1-p-q$ and $\ell_{i,r}(s)=\ell_r(f_i,g_i,s)$.

| Term | Definition |
| --- | --- |
| $M_t(s)$ | $\prod_{i=1}^t L(f_i,g_i,s)$ |
| $C_t(s)$ | $\prod_{i=1}^t\ell_{i,0}(s)$ |
| $F_j(s)$ | $\big[\eta_1\ell_{j,1}(s)+\eta_2\ell_{j,2}(s)\big]\prod_{1\le i\le t,\ i\ne j}\ell_{i,0}(s)$ |

For each observed replacement index $j$, replace the all-clean contribution $C_t(s)$ by $F_j(s)$. The event has weight $p_0^K/K$.

$$
L_{\le t}(s)=M_t(s)+\frac{p_0^K}{K}\sum_{j=1}^t\big[F_j(s)-C_t(s)\big],
\qquad L_{\le0}(s)=1.
$$

**Update.** Normalize weights across $\Omega$.

$$
w_t(s)=
\begin{cases}
L_{\le t}(s),&1\le t\le K,\\
\pi_{t-1}(s)L(f_t,g_t,s),&t>K,
\end{cases}
\qquad
\pi_t(s)=\frac{w_t(s)}{\sum_{v\in\Omega}w_t(v)}.
$$

## 3. Counting matching effective secrets

Let $B=\operatorname{letters}(g)=\{g_i:1\le i\le5\}$. If a letter has a gray mark before a yellow mark among its non-green positions, the feedback is impossible and $V_r(f,g,s)=\varnothing$. For each $b\in B$, let

$$
m_b=\#\{i:g_i=b,\ f_i>0\},\qquad
z_b=\#\{i:g_i=b,\ f_i=0\}.
$$

For feedback that satisfies the ordering rule, $F(e,g)=f$ exactly when:

- $e_i=g_i$ if and only if $f_i=2$.
- For each $b\in B$, $\#\{i:e_i=b\}=m_b$ if $z_b>0$, and $\#\{i:e_i=b\}\ge m_b$ otherwise.

Let $i_1,\ldots,i_m$ list the non-green positions. The greens fix the initial letter counts $n_{0,b}=\#\{i:f_i=2,\ g_i=b\}$. The forced mismatches already contribute

$$
d_0=\#\{i:f_i=2,\ s_i\ne g_i\}+\#\{i:f_i\ne2,\ s_i=g_i\}.
$$

Let $D(j,d,\mathbf n)$ count completions after assigning the first $j$ non-green positions, with distance $d$ already counted and letter counts $\mathbf n=(n_b)_{b\in B}$. At the next position $i=i_{j+1}$,

$$
D(j,d,\mathbf n)
=\sum_{a\in\Sigma\setminus\{g_i\}}
D\!\left(j+1,\ d+\mathbf 1_{\{s_i\ne g_i,\ a\ne s_i\}},\
\mathbf n+(\mathbf 1_{\{a=b\}})_{b\in B}\right).
$$

Each letter outside $B$ leaves $\mathbf n$ unchanged. If $s_i\notin B$, one such letter matches $s_i$ and the other $25-|B|$ contribute the same mismatch term. If $s_i\in B$, all $26-|B|$ letters outside $B$ contribute the same term. This is the multiplicity that reduces the sum.

The count is zero for $d>r$ or for any $n_b>m_b$ with $z_b>0$. At $j=m$, it is one exactly when $d=r$ and the letter-count constraints hold. Thus

$$
|V_r(f,g,s)|=D(0,d_0,\mathbf n_0).
$$

**Caching.** For fixed $(r,f,g,s)$, partial assignments that reach the same $(j,d,\mathbf n)$ share one completion count. Counts can also be reused across pairs $(g,s)$ and $(g',s')$ whose equalities agree at every pair of positions:

$$
g_i=g_j\ \Longleftrightarrow\ g'_i=g'_j,\qquad
s_i=g_j\ \Longleftrightarrow\ s'_i=g'_j.
$$

These equalities preserve the count constraints, distance increments, and transition multiplicities. Thus $|V_r(f,g,s)|=|V_r(f,g',s')|$ for the same $r$ and $f$. The radius-specific likelihoods also agree, and their mixtures can be reused when the radius weights agree.

## 4. Submission

Let $c_*=\pi_t(\mathrm{MAP}_t)$. Submit the MAP word when $c_*\ge\tau(p,q,u)$. The cutoff sets the tolerated posterior error $1-\tau(p,q,u)$. Its schedule is in [Hyperparameters](#hyperparameters).

## 5. Guess selection

### Clean guess scores

For $S\subseteq A_t$, use $\pi_S(s)=\pi_t(s)/\sum_{v\in S}\pi_t(v)$.

$$
m_f(g)=\sum_{\substack{s\in S\\F(s,g)=f}}\pi_S(s),\qquad
H(g)=-\sum_{f:m_f(g)>0}m_f(g)\log m_f(g).
$$

**MAP-adjusted score.**

$$
B_{\mathrm{MAP}}(g)=m_{F(\mathrm{MAP}_t,g)}(g),\qquad
\operatorname{score}(g)=H(g)-\lambda B_{\mathrm{MAP}}(g).
$$

### Noisy guess scores

For a trial guess $g$, set $L_{f,s}=L(f,g,s)$, $P_f=\sum_{s\in S}\pi_S(s)L_{f,s}$, and $z_f=\max_{s\in S}\{\pi_S(s)L_{f,s}\}$. Expected next MAP confidence and readiness to submit are

$$
E(g)=\sum_{f:P_f>0}z_f,\qquad
R(g)=\sum_{\substack{f:P_f>0\\z_f/P_f\ge\tau_{\mathrm{noisy}}}}P_f.
$$

**Challenge information score.**

$$
\widetilde\pi(s)=\alpha\frac{\sqrt{\pi_S(s)}}{\sum_{v\in S}\sqrt{\pi_S(v)}}+\frac{1-\alpha}{|S|}.
$$

$$
I(g)=\sum_{\substack{s\in S,\ f\\L_{f,s}>0}}\widetilde\pi(s)L_{f,s}
\log\frac{L_{f,s}}{\sum_{v\in S}\widetilde\pi(v)L_{f,v}}.
$$

For the divergence term, let $Q_s(f)=L_{f,s}/\sum_{f'}L_{f',s}$. For probability vectors $P,Q$,

$$
\mathrm{JS}(P,Q)=\mathcal E\!\left(\frac{P+Q}{2}\right)
-\frac{\mathcal E(P)+\mathcal E(Q)}2,\qquad
\mathcal E(P)=-\sum_{i:P_i>0}P_i\log P_i.
$$

$$
J(g)=\frac{1}{|S|-1}\sum_{\substack{s\in S\\s\ne\mathrm{MAP}_t}}
\mathrm{JS}(Q_{\mathrm{MAP}_t},Q_s).
$$

For $P_f>0$, let $\pi_{S,f}(s)=\pi_S(s)L_{f,s}/P_f$. The expected entropy gain is

$$
\mathcal E(\pi_S)-\sum_{f:P_f>0}P_f\,\mathcal E(\pi_{S,f}).
$$

### Branch order

Rank probes by

$$
w_{\mathrm{probe}}|\operatorname{letters}(g)|+
\sum_{a\in\operatorname{letters}(g)}|\{s\in\Omega:a\in\operatorname{letters}(s)\}|.
$$

Let $A_{\mathrm{top}}$ be the eligible pool of highest-posterior active candidates. Apply the first eligible branch using the limits in [Hyperparameters](#hyperparameters).

1. **Noisy MAP challenge.** On noisy tracks, apply the challenge gate using the turn, MAP confidence, active-set size, and strength of the runner-up. Use the top posterior candidates as $S$. For a small active set, guess from $S$. Otherwise shortlist $S\cup A_{\mathrm{top}}\cup\text{probe pool}$ by $H(g)$. Maximize $\boldsymbol\theta\cdot(I(g),J(g),R(g),E(g))$.
2. **Small support endgame.** Form $S$ from candidates above the posterior mass floor. Once the support and MAP confidence meet the endgame gate, maximize $E(g)$. Use all guesses if the candidate list fits the guess limit. Otherwise shortlist $S\cup A_{\mathrm{top}}\cup\text{probe pool}$ by $H(g)$.
3. **Track 1 clean split.** Once feedback is clean and the active support is small enough to scan, use $S=A_t$. Maximize $H(g)-\beta\max_f m_f(g)$ over $\Omega$.
4. **Staged clean entropy.** Start with $A_{\mathrm{top}}$ and the highest-ranked probes. Shortlist by $H(g)$ on a small $S$, then maximize $H(g)-\lambda B_{\mathrm{MAP}}(g)$ on a larger $S$. If the active support exceeds the current limit, take the highest-posterior words first and fill the remaining slots by striding through the active list, skipping duplicates.

Both noisy scores use the base radius mixture, including inside the forced window. Impossible feedback has zero likelihood.

## Hyperparameters

### Problem settings

The forced window is $K=3$. Tracks 1–3 use $(p,q)=(0,0),\ (0.33,0.33),\ (0.33,0.66)$.

### Submission cutoffs

| Condition | $\tau(p,q,u)$ | Posterior error allowed |
| --- | ---: | ---: |
| $p+q>0$ | $\tau_{\mathrm{noisy}}=0.9995$ | $0.05\%$ |
| $p=q=0$, $u<50$ | $0.99$ | $1\%$ |
| $p=q=0$, $50\le u<85$ | $0.90$ | $10\%$ |
| $p=q=0$, $u\ge85$ | $0.75$ | $25\%$ |

### Scoring weights

| Parameter | Value | Effect |
| --- | --- | --- |
| MAP bucket penalty $\lambda$ | $0$ for $c_*<0.50$, $0.35$ for $0.50\le c_*<0.85$, $1.25$ for $c_*\ge0.85$ | A larger value favors isolating the current MAP over splitting the whole posterior evenly. |
| Clean-split penalty $\beta$ | $0.75$ | Discourages large feedback buckets. |
| Challenge posterior mixture $\alpha$ | $0.55$ | Gives the normalized square-root posterior weight $\alpha$ and the uniform distribution weight $1-\alpha$. |
| Challenge weights $\boldsymbol\theta$ | $(1,0.35,0.75,0.05)$ on $(I,J,R,E)$ | Balances information gain, separation from the MAP, readiness to submit, and expected next MAP confidence. |
| Probe diversity weight $w_{\mathrm{probe}}$ | $1000$ | Rewards an additional distinct letter relative to candidate letter frequencies. |

### Branch gates and search sizes

| Setting | Value and role |
| --- | --- |
| Candidate and probe pools | $A_{\mathrm{top}}$ contains the top $96$ active words. The probe pool contains the top $250$ probes, of which the top $96$ are used for staged clean entropy. |
| Staged scoring | Support limits $384$ for screening and $960$ for refinement, with a shortlist of $16$. Larger supports improve coverage at higher scoring cost. |
| Top versus stride support | Reserve half the support for top posterior words, or three quarters when $c_*\ge0.05$. The rest samples across the active list. |
| Noisy challenge gate | On $p+q>0$, require $u\ge8$, at least two active words, and $0.50\le c_*<\tau_{\mathrm{noisy}}$. Also require $c_*\ge0.90$, at most $64$ active words, or all of: MAP streak at least $3$ guess decisions, runner-up mass at least $0.08$, and MAP-to-runner-up odds at most $4$. |
| Noisy challenge search | Use the top $6$ active words as $S$. Guess from $S$ if there are at most $64$ active words, otherwise use a shortlist of $40$. |
| Endgame gate and search | Keep words with $\pi_t(s)>0.001$ in $S$. Require $2\le\lvert S\rvert\le24$ and $c_*\ge0.85$. Evaluate at most $32$ guesses with the noisy likelihood. |
| Clean split gate | Require $p=q=0$, $u\ge4$, $u>K$, and $2\le\lvert A_t\rvert\le512$. This limits the cost of evaluating an entire candidate pool. |
