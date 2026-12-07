# SCIENCE LAB | Human × AI — MMT-01 research manuscript, bilingual v0.1
Status: exploratory manuscript; not submission-ready, peer-reviewed, or cleared for public dissemination. Authorship, affiliations, declarations and final approval remain to be established by the human researcher. All quantitative results below refer to simulated economies, not estimates for Japan.

## 日本語
### 財政政策ルールの動学的ストレステスト：供給余力・為替・金融政策を考慮した事前固定シミュレーション
#### 要旨
財政支出の評価は需要だけでなく、供給余力、物価、金融政策、為替、利払いの相互作用に依存する。本稿は、これらの経路を含む合成経済モデルにおいて、四つの簡略化した財政政策ルールを比較する探索的研究である。20年の経路を4種類のショック環境と3種類の財政反応係数の下で生成し、学習用20シードで探索した36候補のうち一つを固定した後、別の60シードで4ルール計2,880経路を評価した。産出ギャップ、2%物価目標からの乖離、財政調整幅の二乗損失は探索型0.691916、ケインズ型0.715302、MMT着想型0.752743、財政規律重視型18.757590であった。探索型の選択は産出ギャップ反応係数0.75であり、物価・債務の直接的反応係数はゼロであった。この差はモデル設定に条件付きであり、日本の政策効果や経済学派の優位を示さない。

#### 1. 背景と研究課題
財政乗数が一定でない可能性を検討する。Miyamotoら（2018）の日本の研究はゼロ金利制約期とそれ以外で政府支出ショックへの産出反応が異なると報告した。Ouliaris・Rochon（2024）は2013年の量的・質的金融緩和導入前後で日本の財政乗数の変化を分析した。両研究の識別方法・期間・ショックの定義は同一ではない。本実験の0.6、1、1.5は感度分析の例示値であり、推定済み構造係数の移植ではない。問いは、共通の合成ショックに対して、事前固定された政策探索が固定係数の安定化ルールを評価集合で上回るか、そして債務・物価の別指標にどのようなトレードオフが現れるかである。

#### 2. 方法
事前固定コードのコミット f28aab87378720baf5683f4717d36a2f81c4ff6b を用いる。初期需給ギャップ−1%、CPIインフレ率2%、GDPデフレーター上昇率2%、政策・債務実効金利代理1%、債務GDP比180%、潜在産出100とし、潜在産出を年1%で伸ばす。すべて例示的初期値である。
状態には需給ギャップ x、CPIインフレ pi、GDPデフレーター pd、為替減価率 fx、輸入物価、政策金利 i、債務利払い率代理 q、名目GDP Y、名目債務 B を含む。政策金利は過去の物価・需給ギャップに反応し、利払い率は政策金利に遅れて調整する。為替は内外金利差と外生ショックに反応する。財政効果は正の需給ギャップに応じて 1/(1+0.4 max(x,0)) で減衰する。CPIとGDPデフレーターは異なる係数で輸入物価・供給ショックに反応する。基礎的財政収支比は0.3x-u（パーセント表示）、名目債務更新は B_t=B_(t-1)(1+q_t/100)−PB_t Y_t/100 とする。
財政操作 u は各期−2〜2に制限する。Aは債務目標に反応する財政規律型、Bは需給・超過インフレに反応するMMT着想型、Cは−0.5xの安定化型、Dは −a x−b max(pi−2,0)−c max(debt_ratio−100,0) とする。36候補のa,b,cはコード内で事前固定した。訓練シード100〜119と評価シード1000〜1059は重複しない。各シードに基準、需要後退、輸入物価上昇、海外金利・供給の複合ショックを適用し、政策間で同じショックを使用する。損失は20期平均の x²+(pi−2)²+0.1u² とし、債務指標は別途報告する。探索の選択は訓練損失のみ、評価結果では再調整しない。

#### 3. 結果
| 政策ルール | 評価損失 | 平均CPI上昇率（%） | 平均絶対需給ギャップ（pp） | 最終債務GDP比の平均（%） |
|---|---:|---:|---:|---:|
| A 財政規律重視 | 18.757590 | 1.369624 | 3.454427 | 139.623351 |
| B MMT着想型 | 0.752743 | 2.177294 | 0.590909 | 122.819081 |
| C ケインズ型 | 0.715302 | 2.203350 | 0.551963 | 124.071003 |
| D グリッド探索型 | 0.691916 | 2.210317 | 0.548844 | 124.120210 |

評価は4×60×4×3=2,880経路（57,600経路内年度計算）で、各政策720経路。これは独立実観測数ではなく、同じシードを複数条件で再利用した合成結果である。Dの訓練最良係数は(a,b,c)=(0.75,0,0)。C比の損失減少は約3.27%。選択されたDはより強い需給ギャップ反応であり、複雑なAIの必要性を示していない。再計算一致、シード集合の非重複、有限値検査を通過した。債務恒等式の最大絶対残差は約5.13×10^-14。これは同一実装内の数値検証であり独立実装再現ではない。

#### 4. 考察と限界
Aの大きな損失は特定の債務目標・操作上限とモデル方程式に依存する。財政規律全般の否定ではない。Dは目的関数上の改善を示す一方、債務や分配はその目的関数に入っていないため社会厚生の優位とは解釈できない。Bの平均終端債務比はDより低いが、これは合成GDP、物価、利払い、税収・支出の仮定から生じた値である。共通の金融政策反応と国内通貨建て名目債務を仮定し、中央銀行バランスシート、外貨債務、制度制約、実質賃金、雇用、分配を十分にモデル化していない。係数較正、因果識別、推定区間、複数目的関数、他の供給関数、モデル誤指定、乱数系列の独立性、独立実装、データ権利確認が必要である。現行データでの予測比較（第8・9段階）と政策因果推定を混同しない。

#### 5. 結論
事前固定された簡略な政策探索を動学モデルの合成ストレス条件で実行し、再現可能な比較を得た。政策の現実的提案には日本の制度・統計を用いた較正、識別仮定、外部検証と不確実性評価が必要である。MMT支持・否定の判定は保留する。

## English
### A Dynamic Stress Test of Fiscal Policy Rules: A Preregistered Synthetic Simulation with Capacity, Exchange Rates, and Monetary Policy
#### Abstract
This exploratory study compares four simplified fiscal-policy rules in a synthetic economy with interacting output, inflation, monetary, exchange-rate, import-price and debt channels. A prespecified grid of 36 candidate rules was selected using 20 training seeds. Four policies were then evaluated over 2,880 twenty-year paths under four shock regimes and three illustrative fiscal-response coefficients using a separate set of 60 seeds. Average stabilization losses were 0.691916 for grid search, 0.715302 for the fixed Keynesian-style rule, 0.752743 for the MMT-inspired rule, and 18.757590 for the debt-targeting rule. The selected grid rule responds only to the output gap, with coefficient 0.75. Results are conditional on the model and do not establish causal effects for Japan or rank schools of economic thought.

#### 1. Introduction
Empirical estimates of fiscal multipliers can depend on monetary regimes and identification methods. Miyamoto et al. (2018) examine Japanese spending shocks under and outside the zero lower bound. Ouliaris and Rochon (2024) investigate policy multipliers before and after Japan's introduction of QQE in 2013. Our response coefficients of 0.6, 1, and 1.5 are illustrative sensitivity anchors, not imported structural estimates. The research question is whether a frozen, constrained grid search improves a stabilization criterion over a fixed rule on a separate synthetic evaluation set, and what trade-offs arise in other model outputs.

#### 2. Methods
The executable design was committed before evaluation (f28aab87378720baf5683f4717d36a2f81c4ff6b). Initial output gap is −1%, CPI inflation and GDP-deflator inflation 2%, the policy rate and effective financing-rate proxy 1%, nominal debt 180% of initial GDP, and potential output 100. Potential output grows at 1% per period. None of these values are calibrated for Japan. Monetary policy responds to lagged inflation and the output gap; the effective financing rate adjusts gradually. Exchange-rate depreciation responds to the interest differential and external disturbances. The output effect of discretionary fiscal action is attenuated by 1/(1+0.4 max(x,0)). CPI and the GDP deflator have distinct import-price and supply-shock coefficients. The primary surplus in percent of nominal GDP is PB=0.3x−u; domestic nominal debt evolves according to B_t=B_(t−1)(1+q_t/100)−PB_t Y_t/100.

The common fiscal action bound is [−2,2]. A is a debt-targeting rule; B is inspired by demand and excess-inflation feedback; C uses u=−0.5x; D searches coefficients in u=−ax−b max(pi−2,0)−c max(debt_ratio−100,0). The code fixes the 36 combinations and tie-break procedure. Training seeds 100–119 and test seeds 1000–1059 are disjoint. Common shocks are used for each policy in baseline, demand-recession, import-price, and foreign-rate/supply regimes. The loss is the twenty-period mean of x²+(pi−2)²+0.1u². Debt metrics are reported separately. Only training loss determines the selected D rule.

#### 3. Results
| Rule | Test loss | Mean CPI inflation (%) | Mean absolute output gap (pp) | Mean final debt/GDP (%) |
|---|---:|---:|---:|---:|
| A Debt targeting | 18.757590 | 1.369624 | 3.454427 | 139.623351 |
| B MMT-inspired | 0.752743 | 2.177294 | 0.590909 | 122.819081 |
| C Keynesian-style | 0.715302 | 2.203350 | 0.551963 | 124.071003 |
| D Grid search | 0.691916 | 2.210317 | 0.548844 | 124.120210 |

The evaluation comprises 720 paths per rule and 57,600 path-period calculations in total; shared seeds and conditions are not independent empirical observations. D selected (a,b,c)=(0.75,0,0) and reduced loss by approximately 3.27% relative to C. This is essentially a stronger output-gap feedback rule, not evidence of a benefit from complex machine learning. Deterministic replay and finite-path checks passed. Maximum absolute debt-accounting residual was about 5.13×10^-14. These tests check internal arithmetic and replay, not external empirical validity.

#### 4. Discussion and limitations
The large loss for A depends on its assumed debt target, action bounds, and model dynamics; it cannot be generalized to fiscal discipline. The objective omits debt and distributional welfare, so D's lower loss is not a normative ranking. B's lower average final debt ratio is a conditional model outcome. Central-bank balance sheets, legal institutions, foreign-currency liabilities, labor outcomes and household distribution are not adequately represented. Fiscal-response parameters, shock distributions and monetary dynamics are not estimated. Identification, independent implementation, uncertainty quantification, alternative welfare functions, seed-dependence tests and empirical validation are required. Data licensing and originality review are incomplete. Revised historical data used in the earlier predictive work do not establish structural causal effects.

#### 5. Conclusion
A reproducible synthetic comparison of fiscal rules has been implemented and tested. It provides a platform for sensitivity analysis, not a forecast or verdict on MMT. Empirical calibration, causal identification, and institutional validation must precede policy conclusions or submission.

## References / 文献
- Miyamoto, W., Nguyen, T. L., & Sergeyev, D. (2018). Government Spending Multipliers under the Zero Lower Bound: Evidence from Japan. American Economic Journal: Macroeconomics, 10(3), 247–277. https://doi.org/10.1257/mac.20170131
- Ouliaris, S., & Rochon, C. (2024). Policy Multipliers in Japan Under QQE. IMF Working Paper 24/113. https://doi.org/10.5089/9798400279003.001
Publisher/IMF pages were rechecked for bibliographic and abstract-level claims. Full-text comparative evidence and uncertainty extraction remain required.

## Reproducibility and disclosures / 再現性と開示
Protocol/code: https://github.com/Cryptoanikiver3/science-lab-video/blob/f28aab87378720baf5683f4717d36a2f81c4ff6b/research/economics/mmt-01/structural-pilot-v11-20261208.js
Result: https://github.com/Cryptoanikiver3/science-lab-video/blob/a6d7ccaf5fef3c5b90d7bdd41a80b901d9f810af/research/economics/mmt-01/structural-pilot-v11-20261208-result.json
Run with Node.js or a compatible JS runtime. Source and output were read back; the run was executed in the current ChatGPT tool session, not CI. This simulation uses no new raw empirical data. No approval for submission, dissemination, authorship, legal or funding declaration is inferred. AI assisted code, analysis and draft preparation; human author responsibility and disclosures need confirmation.