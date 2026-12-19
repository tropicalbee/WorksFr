# Plain LLM baseline

Run date: 2026-12-19
Provider: nvidia, groq

## Result

| Approach | Steps fixed | Rate |
| --- | --- | --- |
| Plain LLM (one shot, code + error) | 165 of 243 | 68% |
| WorksFr (evidence + up to 3 tries) | 198 of 243 | 81% |

0 broken steps of other kinds (shell, output, other) are left out of both rows.

Without steps that need outside data or were never attempted:

| Approach | Steps fixed | Rate |
| --- | --- | --- |
| Plain LLM (one shot, code + error) | 146 of 217 | 67% |
| WorksFr (evidence + up to 3 tries) | 198 of 217 | 91% |

This second table uses a rule added after the run, not in the pre-registered protocol. It leaves out 19 steps that read a data file the tutorial doesn't include or download from the internet, which the offline sandbox can't do, and 7 steps WorksFr never attempted because its check ran out of time.

A fix that ran is not always correct. On 17 of those 19 steps the plain LLM's patch ran only because it replaced the tutorial's data with sample data it made up. WorksFr marked all 19 as fixed but unverified.

## By language

| Language | Broken steps | Plain LLM clean | WorksFr fixed |
| --- | --- | --- | --- |
| python | 142 | 95 | 122 |
| javascript | 31 | 14 | 20 |
| typescript | 4 | 0 | 4 |
| c | 12 | 9 | 12 |
| cpp | 2 | 2 | 2 |
| repl | 52 | 45 | 38 |

## By tutorial

| Tutorial | Broken steps | Plain LLM clean | WorksFr fixed |
| --- | --- | --- | --- |
| The Ultimate Guide to the Pandas Library for Data Science in Python | 10 | 5 | 10 |
| Numpy tutorial | 10 | 9 | 10 |
| <no title> — Eng archive 0.36 documentation | 3 | 3 | 3 |
| Scikit-Learn Tutorial: Python Machine Learning Model Building | Codecademy | 3 | 2 | 2 |
| Matplotlib tutorial | 6 | 6 | 5 |
| Matplotlib | 14 | 11 | 14 |
| An introduction to seaborn — seaborn 0.13.2 documentation | 0 | 0 | 0 |
| CSE 398 Node.js Tutorial | 14 | 4 | 3 |
| Node.js: Tutorial | 0 | 0 | 0 |
| TypeScript: Documentation - TypeScript for JavaScript Programmers | 4 | 4 | 4 |
| TypeScript Tutorial | 2 | 0 | 2 |
| An Introduction to C Programming for First-time Programmers - C Programming Tutorial | 2 | 1 | 2 |
| What is The C Programming Language? A Tutorial for Beginners | 5 | 3 | 5 |
| Java to C++ Transition Tutorial | 28 | 26 | 28 |
| C++ Tutorial | 0 | 0 | 0 |
| Introduction — SciPy v0.9 Reference Guide (DRAFT) | 1 | 1 | 0 |
| Tutorial · sympy/sympy Wiki · GitHub | 5 | 4 | 3 |
| Sympy | RainbowBin | 24 | 23 | 24 |
| Tutorial — NetworkX 3.3 documentation | 6 | 4 | 6 |
| networkx | 0 | 0 | 0 |
| SQLAlchemy ORM Tutorial for Python Developers | 13 | 10 | 12 |
| Python SQLAlchemy: A Tutorial | Built In | 16 | 7 | 16 |
| Pydantic Tutorial: Data Validation in Python Made Simple - KDnuggets | 0 | 0 | 0 |
| Getting started — statsmodels 0.8.0 documentation | 10 | 1 | 3 |
| .. | 13 | 9 | 2 |
| Lodash Tutorial - JavaScript Utility Library | 13 | 5 | 13 |
| 1. Introduction — Lodash 4 Cookbook | 2 | 2 | 2 |
| How can I iterate over rows in a Pandas DataFrame? | 0 | 0 | 0 |
| How do I select rows from a DataFrame based on column values? | 6 | 6 | 6 |
| How do I print the full NumPy array, without truncation? | 0 | 0 | 0 |
| How do I get indices of N maximum values in a NumPy array? | 1 | 1 | 1 |
| How to normalize a numpy array to a unit vector | 0 | 0 | 0 |
| sklearn error ValueError: Input contains NaN, infinity or a value too large for dtype('float64') | 1 | 0 | 1 |
| Save plot to image file instead of displaying it | 0 | 0 | 0 |
| How to put the legend outside the plot | 0 | 0 | 0 |
| Using async/await with a forEach loop | 0 | 0 | 0 |
| How do I pass command line arguments to a Node.js program and receive them? | 0 | 0 | 0 |
| What is TypeScript and why should I use it instead of JavaScript? | 0 | 0 | 0 |
| How to set, clear, and toggle a single bit | 0 | 0 | 0 |
| What does the explicit keyword mean? | 1 | 1 | 1 |
| Read .mat files in Python | 0 | 0 | 0 |
| How can I solve a pair of nonlinear equations using Python? | 0 | 0 | 0 |
| how to draw directed graphs using networkx in python? | 0 | 0 | 0 |
| SQLAlchemy: What's the difference between flush() and commit()? | 1 | 0 | 1 |
| How to parse list of models with Pydantic | 1 | 1 | 1 |
| Weighted standard deviation in NumPy | 0 | 0 | 0 |
| How to do a deep comparison between 2 objects with lodash? | 1 | 1 | 1 |
| 1. Introduction to Numpy | 0 | 0 | 0 |
| Python 正则表达 RegEx | 0 | 0 | 0 |
| Tutorial Setup | 1 | 0 | 1 |
| Creating a publication-quality boxplot (notebook) | 0 | 0 | 0 |
| Introduction to Data Visualization with Seaborn  - Neerja Doshi | 2 | 2 | 0 |
| NumPy | 0 | 0 | 0 |
| Análise de Algoritmos | 0 | 0 | 0 |
| Making networks with Twitter data | 4 | 1 | 4 |
| https://github.com/codingforentrepreneurs/video-membership/blob/HEAD/nbs/Drop%20Database%20Table.ipynb | 0 | 0 | 0 |
| Contrasts Overview | 16 | 10 | 8 |
| Index | 2 | 2 | 2 |
| Markdown Editor Tutorial | 2 | 0 | 2 |

## WorksFr attempts

WorksFr ran clean on attempt 1: 167, attempt 2: 27, attempt 3: 4.

## Library versions

- The Ultimate Guide to the Pandas Library for Data Science in Python: numpy 2.5.5, pandas 3.1.2
- Numpy tutorial: numpy 2.5.5
- <no title> — Eng archive 0.36 documentation: none
- Scikit-Learn Tutorial: Python Machine Learning Model Building | Codecademy: matplotlib 3.11.2, scikit-learn 1.10.0
- Matplotlib tutorial: matplotlib 3.11.2, numpy 2.5.5
- Matplotlib: matplotlib 3.11.2, numpy 2.5.5, pandas 3.1.2
- An introduction to seaborn — seaborn 0.13.2 documentation: seaborn 0.13.2
- CSE 398 Node.js Tutorial: ejs 7.0.2, express 5.3.0, express-generator 4.16.1, formidable 3.5.4, mongoose 9.13.6, socket.io 4.8.4
- Node.js: Tutorial: none
- TypeScript: Documentation - TypeScript for JavaScript Programmers: none
- TypeScript Tutorial: none
- An Introduction to C Programming for First-time Programmers - C Programming Tutorial: none
- What is The C Programming Language? A Tutorial for Beginners: none
- Java to C++ Transition Tutorial: none
- C++ Tutorial: none
- Introduction — SciPy v0.9 Reference Guide (DRAFT): matplotlib 3.11.2, numpy 2.5.5, scipy 1.18.1
- Tutorial · sympy/sympy Wiki · GitHub: sympy 1.14.0
- Sympy | RainbowBin: numpy 2.5.5, sympy 1.14.0
- Tutorial — NetworkX 3.3 documentation: matplotlib 3.11.2, networkx 3.7
- networkx: networkx 3.7
- SQLAlchemy ORM Tutorial for Python Developers: actor 0.0.0, base 0.0.0, pipenv 2026.14.2, sqlalchemy 2.1.10
- Python SQLAlchemy: A Tutorial | Built In: pandas 3.1.2, sqlalchemy 2.1.10
- Pydantic Tutorial: Data Validation in Python Made Simple - KDnuggets: email-validator 2.4.0, pydantic 2.14.4
- Getting started — statsmodels 0.8.0 documentation: none
- ..: numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, seaborn 0.13.2, statsmodels 0.15.0
- Lodash Tutorial - JavaScript Utility Library: lodash 4.18.1
- 1. Introduction — Lodash 4 Cookbook: lodash 4.18.1, lodash.foreach 4.5.0
- How can I iterate over rows in a Pandas DataFrame?: pandas 3.1.2
- How do I select rows from a DataFrame based on column values?: numpy 2.5.5, pandas 3.1.2
- How do I print the full NumPy array, without truncation?: numpy 2.5.5
- How do I get indices of N maximum values in a NumPy array?: none
- How to normalize a numpy array to a unit vector: numpy 2.5.5, scikit-learn 1.10.0
- sklearn error ValueError: Input contains NaN, infinity or a value too large for dtype('float64'): none
- Save plot to image file instead of displaying it: matplotlib 3.11.2
- How to put the legend outside the plot: matplotlib 3.11.2
- Using async/await with a forEach loop: none
- How do I pass command line arguments to a Node.js program and receive them?: none
- What is TypeScript and why should I use it instead of JavaScript?: none
- How to set, clear, and toggle a single bit: none
- What does the explicit keyword mean?: none
- Read .mat files in Python: scipy 1.18.1
- How can I solve a pair of nonlinear equations using Python?: scipy 1.18.1
- how to draw directed graphs using networkx in python?: matplotlib 3.11.2, networkx 3.7
- SQLAlchemy: What's the difference between flush() and commit()?: none
- How to parse list of models with Pydantic: pydantic 2.14.4
- Weighted standard deviation in NumPy: none
- How to do a deep comparison between 2 objects with lodash?: none
- 1. Introduction to Numpy: numpy 2.5.5
- Python 正则表达 RegEx: none
- Tutorial Setup: ipython 9.19.1, matplotlib 3.11.2, numpy 2.5.5, pandas 3.1.2, psutil 7.2.2, scikit-learn 1.10.0, scipy 1.18.1
- Creating a publication-quality boxplot (notebook): matplotlib 3.11.2, numpy 2.5.5, palettable 3.3.3, scipy 1.18.1
- Introduction to Data Visualization with Seaborn  - Neerja Doshi: matplotlib 3.11.2, pandas 3.1.2, seaborn 0.13.2
- NumPy: numpy 2.5.5
- Análise de Algoritmos: matplotlib 3.11.2, numpy 2.5.5
- Making networks with Twitter data: networkx 3.7
- https://github.com/codingforentrepreneurs/video-membership/blob/HEAD/nbs/Drop%20Database%20Table.ipynb: app 0.0.1
- Contrasts Overview: pandas 3.1.2, patsy 1.0.3, statsmodels 0.15.0
- Index: jshint 2.13.6
- Markdown Editor Tutorial: none

## No report

- Rank 2 (python) https://www.datacamp.com/tutorial/pandas: check failed: The site blocks automated reading. Use the bookmarklet or Paste code, or upload the notebook.
- Rank 5 (python) https://www.datacamp.com/community/tutorials/scikit-learn-python: check failed: The site blocks automated reading. Use the bookmarklet or Paste code, or upload the notebook.
- Rank 10 (python) https://datacamp.com/tutorial/seaborn-python-tutorial: check failed: The site blocks automated reading. Use the bookmarklet or Paste code, or upload the notebook.
- Rank 20 (python) https://www.tau.ac.il/~kineret/amit/scipy_tutorial: check failed: No code blocks were found. Use the bookmarklet or Paste code.
- Rank 27 (python) https://www.datacamp.com/tutorial/pydantic: check failed: The site blocks automated reading. Use the bookmarklet or Paste code, or upload the notebook.
- Rank 43 (typescript) https://stackoverflow.com/questions/37233735/interfaces-vs-types-in-typescript: check failed: WorksFr couldn't find runnable code. Paste Python, JavaScript, TypeScript, C or C++ code.
- Rank 46 (c) https://stackoverflow.com/questions/605845/should-i-cast-the-result-of-malloc-in-c: check failed: WorksFr couldn't find runnable code. Paste Python, JavaScript, TypeScript, C or C++ code.
- Rank 47 (cpp) https://stackoverflow.com/questions/11227809/why-is-conditional-processing-of-a-sorted-array-faster-than-of-an-unsorted-array: check failed: WorksFr couldn't find runnable code. Paste Python, JavaScript, TypeScript, C or C++ code.

## Method

Both sides ran on the same day with the same LLM providers and the same sandbox. The tutorial list came from the pre-registered rule in bench/PROTOCOL.md, and WorksFr checked each tutorial fresh for this run. The plain LLM got one request per broken step in Python, JavaScript, TypeScript, C or C++ with only the original code and the error text: no library versions, no documentation or changelog evidence, no earlier code and no tutorial title. It had one reply and no retry. Its patch first went through the same checks the WorksFr repair loop applies before running a patch (valid syntax, not empty, not identical to the original, no error swallowing). It then ran in the same sandbox after the earlier steps of the tutorial were replayed with their final code. A fix counts only when the sandbox run finished without an error, judged by the same function the repair loop uses. One check is left out: the repair loop also requires a patch to keep the names on the failing line, which needs the live step, so the plain LLM is judged slightly more leniently than WorksFr.
