# Benchmark protocol, version 2

## Goal

Compare WorksFr with a plain one-shot LLM fix on the same tutorials, on the same day. The list is chosen by rules fixed before any tutorial was run, so nobody can pick tutorials that favour either side.

## Version 2 changes

Version 2 was fixed before any tutorial was run. Besides the new exclusions below, three changes were made: more libraries were added to the queries, Part B (Stack Overflow) and Part C (old GitHub tutorials) were added, and Part A was trimmed to the first 2 taken tutorials per query, in the logged order, to shorten run time on this machine. The later picks stay in the log marked "dropped". Ranks run 1 to N with no gaps: Part A, then Part B, then Part C.

## Version 1

Version 1 used the search rule alone. Its list had 14 of 32 pages that could not be read (dead links, blocked fetches, unreadable PDFs), two source-code mirrors, one git commit diff and several duplicate URL spellings. Version 2 adds exclusions for these cases. It was fixed before any tutorial was run.

## Part A: web search

Sixteen queries, run in this order, with the number of tutorials taken from each.

| # | Query | Taken | Language |
| --- | --- | --- | --- |
| 1 | pandas tutorial | 2 | python |
| 2 | numpy tutorial | 2 | python |
| 3 | scikit-learn tutorial | 2 | python |
| 4 | matplotlib tutorial | 2 | python |
| 5 | seaborn tutorial | 2 | python |
| 6 | node.js tutorial | 2 | javascript |
| 7 | typescript tutorial | 2 | typescript |
| 8 | c programming tutorial | 2 | c |
| 9 | c++ tutorial | 2 | cpp |
| 10 | scipy tutorial | 2 | python |
| 11 | sympy tutorial | 2 | python |
| 12 | networkx tutorial | 2 | python |
| 13 | sqlalchemy tutorial | 2 | python |
| 14 | pydantic tutorial | 2 | python |
| 15 | statsmodels tutorial | 2 | python |
| 16 | lodash tutorial | 2 | javascript |

That is 32 search tutorials (ranks 1 to 32). Queries 10 to 16 were added before any tutorial was run to cover more libraries. These libraries are widely used, and their tutorials mostly run without internet access, which matters because the sandbox has no network during runs.

For each query, one web search was run and the results were walked in the order returned. A result is taken unless one of these exclusions applies, checked in this order:

1. Unreachable at selection time: the fetch returns a 4xx or 5xx status, refuses the connection or times out, after one retry.
2. PDF or other non-HTML document. WorksFr reads HTML pages, notebooks and Stack Overflow, not PDFs.
3. Not a tutorial page: a source-code mirror, a commit or diff view, a raw file listing.
4. Repeat: the result is the same article as an earlier pick. That means the same URL after lowercasing the host, dropping `www.`, a trailing `.html` or `/`, `/amp/`, tracking parameters and fragments; or the same `rel=canonical`; or the same article under another path (`/tutorial/` and `/community/tutorials/`, `/articles/` and `/article/`); or a translation of it (`/ja/`, `/ru/`). The first one seen is kept. Reason: the same article under another path or language would count its broken steps twice.
5. Fewer than 2 code blocks in the query's language (index, landing and table-of-contents pages, course sales pages).
6. Video-only, or a login or payment is needed to read it.

A slow or long page is never a reason to skip. Nobody judges whether the code looks old or broken. If the first page of results runs out, the query is searched once more and the walk continues in order.

Search date: 2026-12-18. Tool: the WebSearch tool of Claude Code. Pages were checked with WebFetch. Code block counts are approximate. A retry means a second fetch a short time later.

Notes on the run:

- scikit-learn: the first result list ended after 18 results with 3 taken, so the query was searched a second time (extended mode) and the walk continued with the first new result.
- statsmodels pos 14 (a GitHub blob view of a rendered tutorial `.rst`) is taken because it is a tutorial page, not a mirror or listing. lodash pos 4 (a Leanpub sample chapter) shows 9 listings whose text the fetch tool stripped. networkx pos 4 (version 3.2) and sqlalchemy pos 6 (version 2.1) are repeats of the version taken or excluded just before them.
- Pandas position 7 (a Tumblr page) holds its code as plain text bullets, not code blocks, so it counts as having no code blocks.
- The repeat rule was tightened (same article, other path or language) before any tutorial was run. Under it, numpy datacamp /ru/ (translation of the earlier /ja/ page, kept first), codecademy /article/ (same as /articles/) and datacamp seaborn /community/tutorials/ (same as /tutorial/) are repeats. Datacamp machine-learning-python is a repeat of datacamp scikit-learn-python (same title).

### Part A log

Pos is the position in the search results.

#### 1. pandas tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://pandas.pydata.org/pandas-docs/version/0.23/tutorials.html | excluded | unreachable, 404 twice |
| 2 | https://www.freecodecamp.org/news/the-ultimate-guide-to-the-pandas-library-for-data-science-in-python/amp/ | taken | about 80 python blocks |
| 3 | https://www.datacamp.com/tutorial/pandas | taken | 81 python blocks |
| 4 | https://www.cl.cam.ac.uk/teaching/2425/SciComp/tutorial/public/pandas_q.html | excluded | unreachable, 404 twice |
| 5 | https://pandas.pydata.org/pandas-docs/version/0.13/tutorials.html | excluded | unreachable, 404 twice |
| 6 | https://www.freecodecamp.org/news/the-ultimate-guide-to-the-pandas-library-for-data-science-in-python | excluded | repeat of position 2 |
| 7 | https://www.tumblr.com/wonbindatascience/620051566781661184/pandas-tutorial | excluded | no code blocks (code is plain bullet text) |
| 8 | https://www.cl.cam.ac.uk/teaching/2324/SciComp/tutorial/public/pandas_q.html | dropped | about 40 python blocks; dropped: Part A trimmed to 2 per query before any run |
| 9 | https://www.datacamp.com/tutorial/python-rename-column | dropped | about 81 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 2. numpy tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://github.com/abeatson/numpy-tutorial | taken | about 50 python blocks |
| 2 | https://realpython.com/numpy/ | excluded | unreachable, 403 twice |
| 3 | https://obswww.unige.ch/doc/Notebook/Numpy3.html | excluded | unreachable, connection refused twice |
| 4 | https://www.realpython.com/numpy-tutorial | excluded | unreachable, 403 twice |
| 5 | https://cxc.harvard.edu/mta/ASPECT/tool_doc/dev/eng_archive/numpy_tutorial.html | taken | about 7 interactive python snippets (not fenced) |
| 6 | https://www.datacamp.com/ja/tutorial/python-numpy-tutorial | dropped | 44 python blocks; dropped: Part A trimmed to 2 per query before any run |
| 7 | https://www.datacamp.com/ru/tutorial/python-numpy-tutorial | excluded | repeat: translation of position 6 |
| 8 | https://www.academia.edu/49355749/Intro_to_Numpy_with_Examples | excluded | unreachable, 403 twice |
| 9 | https://Tutorialspoint.Com/numpy/numpy_tutorial.pdf | excluded | PDF |
| 10 | https://courses.cs.washington.edu/courses/cse455/25sp/recitation/Numpy_Tutorial.ipynb | dropped | 90 python cells; dropped: Part A trimmed to 2 per query before any run |

#### 3. scikit-learn tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://scikit-learn.org/1.2/tutorial/index.html | excluded | index page, 0 python blocks |
| 2 | https://scikit-learn.org/1.4/tutorial/index.html | excluded | index page, 0 python blocks |
| 3 | https://github.com/larsmans/scikit-learn-tutorial | excluded | repository file listing, 0 python blocks |
| 4 | https://huggingface.co/spaces/Mahesh9/sklearn-rag/raw/main/scikit-learn.org/stable/tutorial/index.html | excluded | index page, 0 python blocks |
| 5 | https://sources.debian.org/src/scikit-learn/0.11.0-2%2Bdeb7u1/doc/tutorial/basic/tutorial.rst | excluded | source-code mirror |
| 6 | https://sources.debian.org/src/scikit-learn/1.4.2+dfsg-8/doc/tutorial/basic/tutorial.rst | excluded | source-code mirror |
| 7 | https://github.com/fly51fly/scipy-2016-sklearn/blob/test/abstract.rst | excluded | 0 python blocks |
| 8 | https://www.datacamp.com/community/tutorials/scikit-learn-python | taken | 10 python blocks |
| 9 | https://pydata.org/seattle2015/schedule/presentation/3/ | excluded | 0 python blocks |
| 10 | https://sourceforge.net/mirror/scikit-learn-tutorial/ | excluded | source-code mirror, 0 python blocks |
| 11 | https://nbviewer.jupyter.org/github/jakevdp/sklearn_tutorial/blob/master/notebooks/Index.ipynb | excluded | unreachable, redirect then 429 twice |
| 12 | https://huggingface.co/spaces/Mahesh9/sklearn-rag/blob/9a5dece9bbc7b1cf8d541226dbe8db79a75cc6fb/scikit-learn.org/stable/tutorial/index.html | excluded | index page, 0 python blocks |
| 13 | https://nbviewer.jupyter.org/github/jakevdp/sklearn_pycon2015/blob/master/notebooks/01-Preliminaries.ipynb | excluded | unreachable, redirect then 429 twice |
| 14 | https://pycon-archive.python.org/2014/schedule/presentation/131 | excluded | 0 python blocks |
| 15 | https://www.w3cschool.cn/doc_scikit_learn/scikit_learn-tutorial-index.html | excluded | unreachable, 404 twice |
| 16 | https://www.codecademy.com/articles/scikit-learn | taken | 14 python blocks |
| 17 | https://www.codecademy.com/article/scikit-learn-tutorial | excluded | repeat of position 16 |
| 18 | https://gael-varoquaux.info/scikit-learn-tutorial/ | excluded | index page, 1 python block |
| 2nd search, 1 | https://www.datacamp.com/tutorial/machine-learning-python | excluded | repeat of position 8 (same title) |
| 2nd search, 2 | https://www.digitalocean.com/community/tutorials/python-scikit-learn-tutorial | excluded | 0 python blocks (article body not in the fetch) |
| 2nd search, 3 | https://www.codecademy.com/article/scikit-learn-tutorial | excluded | repeat of position 16 |
| 2nd search, 4 | https://zerotomastery.io/blog/how-to-use-scikit-learn/ | dropped | 25 python blocks; dropped: Part A trimmed to 2 per query before any run |
| 2nd search, 5 | https://www.codesofphoenix.com/sklearn | dropped | 68 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 4. matplotlib tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://cel.archives-ouvertes.fr/docs/00/90/73/44/PDF/Matplotlib_tutorial.pdf | excluded | PDF (also an access denied screen) |
| 2 | https://github.com/ComputerManComputerSoul/matplotlib-tutorial | taken | about 28 python blocks |
| 3 | https://www.cl.cam.ac.uk/teaching/2324/SciComp/tutorial/public/matplotlib_q.html | taken | about 34 python blocks |
| 4 | https://cxc.harvard.edu/mta/ASPECT/tool_doc/dev/eng_archive/matplotlib_tutorial.html | dropped | 7 python blocks; dropped: Part A trimmed to 2 per query before any run |
| 5 | https://obswww.unige.ch/doc/Notebook/matplotlib3.html | excluded | unreachable, connection refused twice |
| 6 | https://github.com/tk575/matplotlib-tutorial | dropped | about 29 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 5. seaborn tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://seaborn.pydata.org/tutorial/introduction | taken | 18 python blocks |
| 2 | https://datacamp.com/tutorial/seaborn-python-tutorial | taken | 31 python blocks |
| 3 | https://seaborn.pydata.org/tutorial.html | excluded | table of contents, 0 python blocks |
| 4 | https://Tutorialspoint.Com/seaborn/seaborn_tutorial.pdf | excluded | PDF |
| 5 | https://git.fmrib.ox.ac.uk/fsl/win-pytreat/-/commit/e0d4ca81a36f3e5fb653f97b89bd1387c6e7029a | excluded | commit diff view |
| 6 | https://www.datacamp.com/community/tutorials/seaborn-python-tutorial | excluded | repeat of position 2 (same article, other path) |
| 7 | https://realpython.com/python-seaborn/ | excluded | unreachable, 403 twice |
| 8 | https://realpython.com/python-seaborn-tutorial/ | excluded | unreachable, 403 twice |
| 9 | https://tutorialspoint.com/seaborn/index.htm | excluded | landing page, 0 python blocks |
| 10 | https://moodle.umontpellier.fr/course/view.php?id=46008 | dropped | about 57 python blocks (guest access); dropped: Part A trimmed to 2 per query before any run |
| 11 | https://mode.com/python-tutorial/libraries/seaborn/ | excluded | 0 python blocks |
| 12 | https://briankolowitz.github.io/data-focused-python/lectures/Topic 11 - Data Processing and Visualization Part 2/04 - The Ultimate Python Seaborn Tutorial.html | excluded | unreachable, SSL error twice |
| 13 | https://www.scribd.com/document/426966396/seaborn-tutorial-pdf | excluded | body not readable without sign in, no code visible |
| 14 | https://towardsdatascience.com/all-you-need-to-know-about-seaborn-6678a02f31ff | excluded | unreachable, 403 twice |
| 15 | https://github.com/Nish2288/seaborn-tutorial | excluded | file listing, 0 python blocks |
| 16 | https://www.scribd.com/document/773334669/Python-Seaborn-Tutorial-For-Beginners-Start-Visualizing-Data-DataCamp | excluded | body not readable without sign in, no code visible |
| 17 | https://stephen137.github.io/posts/Seaborn/Seaborn.html | excluded | unreachable, 301 then 404 twice |
| 18 | https://medium.com/edureka/python-seaborn-tutorial-646fdddff322 | excluded | unreachable, 403 twice |
| 19 | https://nbviewer.org/github/minireference/noBSstats/blob/main/tutorials/seaborn_tutorial.ipynb | excluded | unreachable, 429 twice |
| 20 | https://zye306.github.io/python_tutorial/4_data_visual/seaborn.html | dropped | 7 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 6. node.js tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://developer.ibm.com//tutorials/learn-nodejs-installing-node-nvm-and-vscode/ | excluded | 0 javascript blocks (shell only) |
| 2 | https://www.cse.lehigh.edu/~spear/cse398/tutorials/nodejs.html | taken | about 39 javascript blocks |
| 3 | https://learn.microsoft.com/en-us/windows/dev-environment/javascript/nodejs-beginners-tutorial | excluded | fetch returned a setup page with 0 javascript blocks |
| 4 | https://github.com/MartinChavez/Node.js-Tutorial | taken | 4 javascript blocks |
| 5 | https://Tutorialspoint.Com/nodejs/nodejs_tutorial.pdf | excluded | PDF |
| 6 | https://github.com/netchaev/HackSocNodeTutorial | excluded | 0 javascript blocks |
| 7 | https://www.digitalocean.com/community/tutorial-series/how-to-code-in-node-js | excluded | series index, 0 javascript blocks |
| 8 | https://www.scribd.com/doc/108949229/Node-Beginner | excluded | body not readable without sign in, no code visible |
| 9 | https://de.slideshare.net/HarikaReddy115/nodejs-tutorial-140281520 | excluded | unreachable, host not found twice |
| 10 | https://www.nodebeginner.org | dropped | 7 javascript blocks; dropped: Part A trimmed to 2 per query before any run |

#### 7. typescript tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://code.visualstudio.com/docs/typescript/typescript-tutorial.md | excluded | 1 typescript block |
| 2 | https://typescriptlang.org/docs/handbook/typescript-in-5-minutes | taken | 16 typescript blocks |
| 3 | https://TypeScriptlang.org/docs/handbook/typescript-in-5-minutes.html | excluded | repeat of position 2 |
| 4 | https://www.w3schools.com/TYPESCRIPT/typescript_syllabus.php | excluded | syllabus page, 1 typescript block |
| 5 | https://www.w3schools.com/typescript/typescript_syllabus.php | excluded | syllabus page, 1 typescript block |
| 6 | https://tutorialspoint.com/typescript/index.htm | taken | 5 blocks, at least 2 typescript |
| 7 | https://github.com/Mengsreang-Chhoeung/typescript-tutorial | excluded | file listing, 0 typescript blocks |
| 8 | https://web.njit.edu/~mjk76/teaching/cs490-au23/tutorials/week1-typescript-basics.html | excluded | unreachable, 404 twice |
| 9 | https://www.freecodecamp.org/news/learn-typescript-in-5-minutes-13eda868daeb/ | dropped | 8 typescript blocks; dropped: Part A trimmed to 2 per query before any run |

#### 8. c programming tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://www.uio.no/studier/emner/matnat/ifi/IN3200/v20/teaching-material/in3200-02-ctutorial.pdf | excluded | PDF |
| 2 | https://blog.udemy.com/c-tutorial-learn-c-in-20-minutes/ | excluded | unreachable, 403 twice |
| 3 | https://personal.ntu.edu.sg/ehchua/programming/cpp/c0_Introduction.html | taken | about 11 c blocks |
| 4 | https://www.academia.edu/4151694/C_Programming | excluded | unreachable, 403 twice |
| 5 | https://uio.no/studier/emner/matnat/ifi/IN3200/v22/teaching-material/in3200-02-ctutorial.pdf | excluded | PDF |
| 6 | https://phy.ntnu.edu.tw/~cchen/pdf/ctutor.pdf | excluded | PDF |
| 7 | https://www.freecodecamp.org/news/what-is-the-c-programming-language-beginner-tutorial/amp/ | taken | 18 c blocks |
| 8 | https://Tutorialspoint.Com/cprogramming/cprogramming_tutorial.pdf | excluded | PDF |
| 9 | https://www.scribd.com/document/384388207/C-Tutorial | excluded | body not readable without sign in, no code visible |
| 10 | https://www.freecodecamp.org/news/what-is-the-c-programming-language-beginner-tutorial/ | excluded | repeat of position 7 |
| 11 | https://www.site.uottawa.ca/~nella068/files/C-intro-Handley.pdf | excluded | PDF |
| 12 | https://fr.slideshare.net/VishalKumarCV/ctutor-14011649 | excluded | unreachable, host not found twice |
| 13 | https://fr.slideshare.net/slideshow/c-tutorialspdf/265119957 | excluded | unreachable, host not found twice |
| 14 | https://forums.parallax.com/uploads/attachments/63425/85410.pdf | excluded | PDF |
| 15 | https://bigwww.epfl.ch/resources/c/ctutorial_kernighan.html | dropped | about 45 c blocks; dropped: Part A trimmed to 2 per query before any run |

#### 9. c++ tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://student.cs.uwaterloo.ca/~cssystem/C++Tutorial.pdf | excluded | PDF |
| 2 | https://www.student.cs.uwaterloo.ca/~cs343/documents/C++Tutorial.pdf | excluded | PDF |
| 3 | https://www.academia.edu/363766/c_language_tutorial | excluded | unreachable, 403 twice |
| 4 | https://ece.northeastern.edu/courses/eceu326/2004sp/tutorial_C++_eceu520.pdf | excluded | PDF |
| 5 | https://cgvr.cs.uni-bremen.de/teaching/programming_literatur/java_to_c++_tutorial.html | taken | about 50 c++ blocks |
| 6 | https://bracke.web.cern.ch/HTML/CPP/tutorial/tut0-1.html | excluded | unreachable, host not found twice |
| 7 | https://www.cs.oswego.edu/~msoavelo/CSC344/Other/C++ Tutorial.pdf | excluded | PDF |
| 8 | https://tutorialspoint.com/cplusplus/index.htm | taken | 2 c++ blocks (landing-style page, but at the 2 block line) |
| 9 | https://cs.brown.edu/courses/cs149/handouts/javatoc.shtml | dropped | about 75 c++ blocks; dropped: Part A trimmed to 2 per query before any run |

#### 10. scipy tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://docs.scipy.org/doc/scipy-0.9.0/reference/tutorial/general.html | taken | 3 python snippets (`>>>`) |
| 2 | https://docs.scipy.org/doc/tutorial/general.html | excluded | repeat of position 1 (same chapter, other version path) |
| 3 | https://obswww.unige.ch/doc/Notebook/scipy3.html | excluded | unreachable, host refuses connections (same host failed on every fetch) |
| 4 | https://www.tau.ac.il/~kineret/amit/scipy_tutorial | taken | about 34 python blocks (after a 301 to the trailing slash) |
| 5 | https://obswww.unige.ch/doc/rst/Tutorials/python2/scipy.html | excluded | unreachable, same host |
| 6 | https://sites.math.washington.edu/~morrow/464_08/Numpy.pdf | excluded | PDF |
| 7 | https://scipy-lectures.org/ | excluded | table of contents, 0 python blocks |
| 8 | https://www1.spms.ntu.edu.sg/~ydchong/teaching/PH4505-00.htm | dropped | 11 python blocks (after a 301 to spmslabs.sg); dropped: Part A trimmed to 2 per query before any run |

#### 11. sympy tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://is.muni.cz/el/ped/podzim2024/FC2825/um/sympy_tutorial.txt?lang=en | excluded | non-HTML document (plain text) |
| 2 | https://courses.grainger.illinois.edu/TAM210/sympy_tutorial.pdf | excluded | PDF |
| 3 | https://www.github.com/sympy/sympy/wiki/Tutorial | taken | about 25 interactive python snippets |
| 4 | https://www.cfm.brown.edu/people/dobrush/am33/SymPy/index.html | excluded | unreachable, connection refused twice |
| 5 | https://github.com/minireference/sympy_tutorial | excluded | repository listing, 0 python blocks |
| 6 | https://www.tutorialspoint.com/sympy/index.htm | excluded | index page, 0 python blocks |
| 7 | https://cfp.scipy.org/2023/talk/LJQPVT/ | excluded | 0 python blocks |
| 8 | https://omz-software.com/pythonista2/docs/sympy/tutorial/preliminaries.html | excluded | 1 python block |
| 9 | https://phys.ufl.edu/courses/phy3101/fall18/programming_sympy.shtml | excluded | unreachable, 404 twice |
| 10 | https://osgeo.cn/sympy/tutorials/intro-tutorial/index.html | excluded | landing page, 0 python blocks |
| 11 | https://bio-it.embl.de/coding-club/sympy-tutorial/ | excluded | unreachable, host not found twice |
| 12 | https://www.scribd.com/document/614436380/Sympy-Tutorial | excluded | body not readable without sign in, no code visible |
| 13 | https://www.tutorialspoint.com/sympy/sympy_pdf_version.htm | excluded | download page, 0 python blocks |
| 14 | https://rubbish-and-world.github.io/2022/03/18/miscellaneous/Sympy | taken | 37 python blocks |
| 15 | https://eg.bucknell.edu/~phys310/jupyter/sympy_1.html | dropped | 36 python cells; dropped: Part A trimmed to 2 per query before any run |

#### 12. networkx tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://bu.edu/networks/files/2012/08/networkx_tutorial.pdf | excluded | PDF |
| 2 | https://sources.debian.org/src/networkx/3.4.2-4/doc/tutorial.md | excluded | source-code mirror |
| 3 | https://networkx.org/documentation/networkx-3.3/tutorial.html | taken | about 65 python blocks |
| 4 | https://networkx.org/documentation/networkx-3.2/tutorial.html | excluded | repeat of position 3 (same tutorial, other version path) |
| 5 | https://sources.debian.org/src/networkx/2.5%2Bds-2/doc/tutorial.rst | excluded | source-code mirror |
| 6 | https://www.eecs.yorku.ca/~papaggel/courses/eecs4414/docs/tutorials/networkx.pdf | excluded | PDF |
| 7 | https://www.cl.cam.ac.uk/teaching/1617/L109/l109-tutorial2017.pdf | excluded | PDF |
| 8 | https://www.dcc.fc.up.pt/~pribeiro/aulas/ns2526/networkx.html | taken | 8 python cells (a very long notebook page; only the first 100000 characters were read) |
| 9 | https://www.slideshare.net/slideshow/networkx-tutorial/12877198 | excluded | unreachable, host not found |
| 10 | https://www.dcc.fc.up.pt/~pribeiro/aulas/ns2425/networkx.html | excluded | repeat of position 8 (same title, earlier year) |
| 11 | https://bio-it.embl.de/coding-club/networkx-tutorial/ | excluded | unreachable, host not found twice |
| 12 | https://www.cl.cam.ac.uk/~cm542/teaching/2011/stna-pdfs/stna-lecture11.pdf | excluded | PDF |
| 13 | https://www.slideshare.net/slideshow/nx-tutorial-basics/12877098 | excluded | unreachable, host not found twice |
| 14 | https://www.scribd.com/document/385881708/nx-tutorial-pdf | excluded | body not readable without sign in, no code visible |
| 15 | https://algrx.github.io/docs/python/examples/networkx-tutorial.html | dropped | 14 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 13. sqlalchemy tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://sources.debian.org/data/main/s/sqlalchemy/0.3.1-2/doc/tutorial.html | excluded | source-code mirror |
| 2 | https://sources.debian.org/data/main/s/sqlalchemy/0.3.1-2/doc/build/content/tutorial.txt | excluded | source-code mirror |
| 3 | https://pycon-archive.python.org/2013/schedule/presentation/16 | excluded | 0 python blocks |
| 4 | https://auth0.com/blog/sqlalchemy-orm-tutorial-for-python-developers/ | taken | 18 python blocks |
| 5 | https://docs.sqlalchemy.org/en/14/tutorial/ | excluded | tutorial overview page, 1 python block |
| 6 | https://docs.sqlalchemy.org/en/21/tutorial/ | excluded | repeat of position 5 (same page, other version path) |
| 7 | https://github.com/hackersandslackers/sqlalchemy-tutorial | excluded | repository listing, 0 python blocks |
| 8 | https://pycon-archive.python.org/2014/schedule/presentation/75 | excluded | 0 python blocks |
| 9 | https://builtin.com/data-science/python-sqlalchemy | taken | 12 python blocks |
| 10 | https://betterstack.com/community/guides/scaling-python/sqlalchemy-orm/ | dropped | 15 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 14. pydantic tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://www.datacamp.com/tutorial/pydantic | taken | 22 python blocks |
| 2 | https://www.datacamp.com/sv/tutorial/pydantic | excluded | repeat of position 1 (translation) |
| 3 | https://realpython.com/python-pydantic/ | excluded | unreachable, 403 twice |
| 4 | https://realpython.com/python-data-validation/ | excluded | unreachable, 403 |
| 5 | https://medium.com/@adarishanmukh15501/pydantic-tutorial-9cf16dbfde08 | excluded | unreachable, 403 twice |
| 6 | https://www.udemy.com/course/pydantic | excluded | course sales page (not fetched) |
| 7 | https://www.patreon.com/coreyms/posts/python-pydantic-142318196 | excluded | unreachable, 403 |
| 8 | https://documentation.suse.com/sbp/devel-tools/pdf/SBP-pydantic_en.pdf | excluded | PDF |
| 9 | https://www.kdnuggets.com/?p=164773 | taken | 5 python blocks |
| 10 | https://betterstack.com/community/guides/scaling-python/pydantic-explained/ | dropped | 14 python blocks; dropped: Part A trimmed to 2 per query before any run |

#### 15. statsmodels tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://mode.com/python-tutorial/libraries/statsmodels | excluded | 0 python blocks |
| 2 | https://www.statsmodels.org/dev/_sources/examples/index.rst.txt | excluded | raw source file of an index (not fetched) |
| 3 | https://www.statsmodels.org/0.8.0/gettingstarted.html | taken | 19 python cells |
| 4 | https://cvw.cac.cornell.edu/python-data-science/modeling-statistics/statistical-modeling | excluded | 0 python blocks |
| 5 | https://pyvideo.org/scipy-2012/statsmodels.html | excluded | video-only listing, 0 python blocks |
| 6 | https://nbviewer.jupyter.org/gist/vincentarelbundock/3485014 | excluded | unreachable, redirect then 429 twice |
| 7 | https://learn.saylor.org/mod/page/view.php?id=55060 | excluded | 0 python blocks |
| 8 | https://www.pluralsight.com/courses/statsmodels-building-statistical-models | excluded | unreachable, 404 (also a course page) |
| 9 | https://sources.debian.org/src/statsmodels/0.13.5%2Bdfsg-7/docs/source/gettingstarted.rst | excluded | source-code mirror |
| 10 | https://github.com/ChadFulton/statsmodels/wiki/Examples | excluded | index of links, 0 python blocks |
| 11 | https://github-redirect.dependabot.com/statsmodels/statsmodels/wiki/Examples | excluded | index of links, 0 python blocks (redirects to the github.com wiki page) |
| 12 | https://digitalskills.nottingham.ac.uk/applied_python/episodes/06-regression_analysis_and_modelling.html | excluded | unreachable, 404 twice |
| 13 | https://www.slideshare.net/slideshow/12-introduction-to-modeling-libraries-in-python-pdf/279656398 | excluded | unreachable, slideshare host not found on every fetch (this URL itself not fetched) |
| 14 | https://www.github.com/GaelVaroquaux/stats_in_python_tutorial/blob/master/index.rst | taken | about 31 python snippets (`>>>`) |
| 15 | https://www.datacamp.com/courses/introduction-to-regression-with-statsmodels-in-python | excluded | course sales page, 0 python blocks |
| 16 | https://shiny.abdn.ac.uk/Stats/R_Python_tutorial/linear-models-in-python.html | excluded | unreachable, certificate error twice |
| 17 | https://learn.saylor.org/mod/page/view.php?id=55062 | excluded | 0 python blocks |
| 18 | https://docs.w3cub.com/statsmodels/gettingstarted | dropped | 13 python cells; dropped: Part A trimmed to 2 per query before any run |

#### 16. lodash tutorial

| Pos | URL | Result | Reason |
| --- | --- | --- | --- |
| 1 | https://tutorialspoint.com/lodash/index.htm | excluded | index page, 0 javascript blocks |
| 2 | https://ftp.tutorialspoint.com/lodash/index.htm | excluded | same page as position 1 (not fetched), which has 0 javascript blocks |
| 3 | https://www.zetcode.com/javascript/lodash | taken | 34 javascript blocks |
| 4 | https://leanpub.com/read/lodashcookbook/leanpub-auto-introduction | taken | 9 listings (sample chapter; the fetch stripped their text) |
| 5 | https://www.udemy.com/course/lodash-the-complete-guide/ | excluded | course sales page (not fetched) |
| 6 | https://dev.to/tech-dev-blog/become-a-javascript-pro-with-these-top-lodash-tips-1cj | excluded | unreachable, 404 twice |
| 7 | https://leanpub.com/lodashcookbook/read | excluded | repeat of position 4 (same book) |
| 8 | https://www.javaguides.net/2019/06/lodash-tutorial-for-beginners.html | dropped | 18 javascript blocks; dropped: Part A trimmed to 2 per query before any run |

## Part B: Stack Overflow

The user's script fetched the public Stack Exchange API and saved the answers in `.scratch/bench/so.json`, so Part B is reproducible from that file. Fetch time, from the file's `fetched` field: 2026-12-18T18:03:58.

- Questions: `https://api.stackexchange.com/2.3/questions?order=desc&sort=votes&tagged=<TAG>&site=stackoverflow&pagesize=30&filter=default`
- Accepted answer: `https://api.stackexchange.com/2.3/answers/<id>?site=stackoverflow&filter=withbody`

Counts: 2 questions each from pandas, numpy, scikit-learn, matplotlib, node.js (javascript), typescript, c and c++ (cpp), and 1 each from scipy, sympy, networkx, sqlalchemy, pydantic, statsmodels and lodash (javascript). That is 23 questions (ranks 33 to 55).

Rule: walk the questions in the API's vote order. Take a question when `is_answered` is true and it has an `accepted_answer_id`. Exclude it only if the accepted answer has fewer than 2 lines of code (non-empty lines inside `<pre><code>` in the answer body), or if the question URL repeats. A question without an accepted answer is not taken. The entry URL is the question's `link`, and the query is `stackoverflow:<tag>`. The script `.scratch/bench/partb.py` applies the rule. It counts code lines but does not check the code's language, so the language comes from the tag.

### Part B log

Every question looked at, in vote order per tag. Score is the question's vote count.

| Tag | Pos | URL | Score | Result | Reason |
| --- | --- | --- | --- | --- | --- |
| pandas | 1 | https://stackoverflow.com/questions/16476924/how-can-i-iterate-over-rows-in-a-pandas-dataframe | 4253 | taken | 8 code lines |
| pandas | 2 | https://stackoverflow.com/questions/17071871/how-do-i-select-rows-from-a-dataframe-based-on-column-values | 3635 | taken | 52 code lines |
| numpy | 1 | https://stackoverflow.com/questions/1987694/how-do-i-print-the-full-numpy-array-without-truncation | 929 | taken | 3 code lines |
| numpy | 2 | https://stackoverflow.com/questions/6910641/how-do-i-get-indices-of-n-maximum-values-in-a-numpy-array | 839 | taken | 11 code lines |
| scikit-learn | 1 | https://stackoverflow.com/questions/21030391/how-to-normalize-a-numpy-array-to-a-unit-vector | 331 | taken | 7 code lines |
| scikit-learn | 2 | https://stackoverflow.com/questions/24458645/label-encoding-across-multiple-columns-in-scikit-learn | 326 | not taken | not answered or no accepted answer |
| scikit-learn | 3 | https://stackoverflow.com/questions/17197492/is-there-a-library-function-for-root-mean-square-error-rmse-in-python | 274 | not taken | not answered or no accepted answer |
| scikit-learn | 4 | https://stackoverflow.com/questions/31323499/sklearn-error-valueerror-input-contains-nan-infinity-or-a-value-too-large-for | 272 | taken | 4 code lines |
| matplotlib | 1 | https://stackoverflow.com/questions/332289/how-do-i-change-the-size-of-figures-drawn-with-matplotlib | 3267 | not taken | not answered or no accepted answer |
| matplotlib | 2 | https://stackoverflow.com/questions/9622163/save-plot-to-image-file-instead-of-displaying-it | 1808 | taken | 4 code lines |
| matplotlib | 3 | https://stackoverflow.com/questions/4700614/how-to-put-the-legend-outside-the-plot | 1734 | taken | 8 code lines |
| node.js | 1 | https://stackoverflow.com/questions/22343224/whats-the-difference-between-tilde-and-caret-in-package-json | 5616 | excluded | accepted answer has 0 code line(s) |
| node.js | 2 | https://stackoverflow.com/questions/37576685/using-async-await-with-a-foreach-loop | 3354 | taken | 14 code lines |
| node.js | 3 | https://stackoverflow.com/questions/19578796/what-is-the-save-option-for-npm-install | 3165 | excluded | accepted answer has 0 code line(s) |
| node.js | 4 | https://stackoverflow.com/questions/4351521/how-do-i-pass-command-line-arguments-to-a-node-js-program-and-receive-them | 3147 | taken | 10 code lines |
| typescript | 1 | https://stackoverflow.com/questions/37233735/interfaces-vs-types-in-typescript | 2813 | taken | 8 code lines |
| typescript | 2 | https://stackoverflow.com/questions/12694530/what-is-typescript-and-why-should-i-use-it-instead-of-javascript | 1941 | taken | 18 code lines |
| c | 1 | https://stackoverflow.com/questions/1642028/what-is-the-operator-in-c-c | 10271 | excluded | accepted answer has 1 code line(s) |
| c | 2 | https://stackoverflow.com/questions/1711631/improve-insert-per-second-performance-of-sqlite | 3424 | excluded | accepted answer has 0 code line(s) |
| c | 3 | https://stackoverflow.com/questions/47981/how-to-set-clear-and-toggle-a-single-bit | 3175 | taken | 22 code lines |
| c | 4 | https://stackoverflow.com/questions/21593/what-is-the-difference-between-include-filename-and-include-filename | 3167 | not taken | not answered or no accepted answer |
| c | 5 | https://stackoverflow.com/questions/605845/should-i-cast-the-result-of-malloc-in-c | 2835 | taken | 2 code lines |
| c++ | 1 | https://stackoverflow.com/questions/11227809/why-is-conditional-processing-of-a-sorted-array-faster-than-of-an-unsorted-array | 27550 | taken | 14 code lines |
| c++ | 2 | https://stackoverflow.com/questions/1642028/what-is-the-operator-in-c-c | 10271 | excluded | accepted answer has 1 code line(s) |
| c++ | 3 | https://stackoverflow.com/questions/388242/the-definitive-c-book-guide-and-list | 4226 | not taken | not answered or no accepted answer |
| c++ | 4 | https://stackoverflow.com/questions/57483/what-are-the-differences-between-a-pointer-variable-and-a-reference-variable | 3961 | not taken | not answered or no accepted answer |
| c++ | 5 | https://stackoverflow.com/questions/121162/what-does-the-explicit-keyword-mean | 3798 | taken | 20 code lines |
| scipy | 1 | https://stackoverflow.com/questions/874461/read-mat-files-in-python | 599 | taken | 2 code lines |
| sympy | 1 | https://stackoverflow.com/questions/8739227/how-can-i-solve-a-pair-of-nonlinear-equations-using-python | 99 | taken | 7 code lines |
| networkx | 1 | https://stackoverflow.com/questions/20133479/how-to-draw-directed-graphs-using-networkx-in-python | 171 | taken | 24 code lines |
| sqlalchemy | 1 | https://stackoverflow.com/questions/4201455/sqlalchemy-whats-the-difference-between-flush-and-commit | 724 | taken | 27 code lines |
| pydantic | 1 | https://stackoverflow.com/questions/55762673/how-to-parse-list-of-models-with-pydantic | 124 | taken | 13 code lines |
| statsmodels | 1 | https://stackoverflow.com/questions/19991445/run-an-ols-regression-with-pandas-data-frame | 138 | not taken | not answered or no accepted answer |
| statsmodels | 2 | https://stackoverflow.com/questions/2413522/weighted-standard-deviation-in-numpy | 129 | taken | 11 code lines |
| lodash | 1 | https://stackoverflow.com/questions/13789618/differences-between-lodash-and-underscore-js | 1727 | excluded | accepted answer has 0 code line(s) |
| lodash | 2 | https://stackoverflow.com/questions/19965844/lodash-difference-between-extend-assign-and-merge | 532 | excluded | accepted answer has 0 code line(s) |
| lodash | 3 | https://stackoverflow.com/questions/31683075/how-to-do-a-deep-comparison-between-2-objects-with-lodash | 516 | taken | 8 code lines |

## Part C: old popular GitHub tutorials

Reason: popular tutorials that are no longer updated are the ones most likely to have broken steps. Search date: 2026-12-18. Source: the GitHub search API, read only (`gh api -X GET search/repositories`).

Queries, 1 repo each, in this order: pandas, numpy, scikit-learn, matplotlib, seaborn, scipy, sympy, networkx, sqlalchemy, pydantic, statsmodels (python); node.js, lodash (javascript); typescript; "c programming" (c); "c++" (cpp). Query text: `<name> tutorial stars:>=200 pushed:<2023-01-01`, sorted by stars, 10 results per page. If a query gave no qualifying repo, it was rerun once with `stars:>=50` and the log says so.

Walk the repos in star order. Take the repo URL if its README has at least 2 code blocks in the query's language (fenced blocks labeled with the language, or unlabeled fenced blocks that look like it; indented blocks and HTML code are not counted). Otherwise, for python only, take the first `.ipynb` in the default branch tree in sorted path order (`repos/<owner>/<repo>/git/trees/HEAD?recursive=1`, sorted by plain string order), as a `github.com/<owner>/<repo>/blob/HEAD/<path>` URL, if it has at least 2 code cells. Notebook paths inside `.ipynb_checkpoints/` are Jupyter's automatic backup copies, not tutorial material, so they are skipped when walking the sorted tree (rule fixed before any run; it changed the numpy pick from a checkpoint copy of `36_regex.ipynb` to `basic/36_regex.ipynb`). URLs are percent-encoded (spaces as `%20`). Otherwise exclude the repo and go to the next one. A repo already taken in Part A or in an earlier Part C pick is excluded. Query names in entries are `github:<name>`. The script `.scratch/bench/partc.py` applies the rule.

Result: 12 picks. No repo qualified for sqlalchemy, lodash, "c programming" and "c++", even at 50 stars.

### Part C log

| Query | Stars filter | Repo | Stars | Last push | Result | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| pandas | >=200 | edyoda/data-science-complete-tutorial | 1838 | 2022-10-31 | taken | README has 0 python blocks; first notebook has 24 code cells; taken URL https://github.com/edyoda/data-science-complete-tutorial/blob/HEAD/1.%20Introduction%20to%20Numpy.ipynb |
| numpy | >=200 | MorvanZhou/tutorials | 13120 | 2020-12-22 | taken | README has 0 python blocks; first notebook has 23 code cells; taken URL https://github.com/MorvanZhou/tutorials/blob/HEAD/basic/36_regex.ipynb |
| scikit-learn | >=200 | edyoda/data-science-complete-tutorial | 1838 | 2022-10-31 | excluded | repo already taken in Part A or Part C |
| scikit-learn | >=200 | ogrisel/parallel_ml_tutorial | 1586 | 2016-10-04 | taken | README has 0 python blocks; first notebook has 66 code cells; taken URL https://github.com/ogrisel/parallel_ml_tutorial/blob/HEAD/notebooks/00%20-%20Tutorial%20Setup%20.ipynb |
| matplotlib | >=200 | jbmouret/matplotlib_for_papers | 2208 | 2022-11-20 | taken | README has 0 python blocks; first notebook has 12 code cells; taken URL https://github.com/jbmouret/matplotlib_for_papers/blob/HEAD/boxplot.ipynb |
| seaborn | >=200 | neerjad/DataVisualization | 279 | 2020-06-13 | taken | README has 0 python blocks; first notebook has 19 code cells; taken URL https://github.com/neerjad/DataVisualization/blob/HEAD/02%20-%20Introduction%20to%20Data%20Visualization%20with%20Seaborn.ipynb |
| scipy | >=200 | matplotlib/AnatomyOfMatplotlib | 1249 | 2021-08-14 | taken | README has 0 python blocks; first notebook has 16 code cells; taken URL https://github.com/matplotlib/AnatomyOfMatplotlib/blob/HEAD/AnatomyOfMatplotlib-Part0-Intro2NumPy.ipynb |
| sympy | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (0 repos looked at) |
| sympy | >=50 | sympy/scipy-2017-codegen-tutorial | 67 | 2018-01-30 | excluded | README blocks: 0; notebook: index.ipynb has 1 code cells |
| sympy | >=50 | the-akira/Python-Matematica | 62 | 2022-05-20 | taken | README has 0 python blocks; first notebook has 35 code cells; taken URL https://github.com/the-akira/Python-Matematica/blob/HEAD/jupyter_notebooks/analise_algoritmos.ipynb |
| networkx | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (0 repos looked at) |
| networkx | >=50 | sarguido/networkx-tutorial | 95 | 2015-04-09 | taken | README has 0 python blocks; first notebook has 12 code cells; taken URL https://github.com/sarguido/networkx-tutorial/blob/HEAD/materials/answers/lesson_answers.ipynb |
| sqlalchemy | >=200 | Microndgt/The-Flask-Mega-Tutorial | 225 | 2018-06-01 | excluded | README blocks: 0; notebook: no .ipynb |
| sqlalchemy | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (1 repos looked at) |
| sqlalchemy | >=50 | Microndgt/The-Flask-Mega-Tutorial | 225 | 2018-06-01 | excluded | README blocks: 0; notebook: no .ipynb |
| sqlalchemy | >=50 | auth0-blog/sqlalchemy-orm-tutorial | 104 | 2017-12-05 | excluded | README blocks: 0; notebook: no .ipynb |
| sqlalchemy | >=50 | besnik/tutorials | 102 | 2020-03-28 | excluded | README blocks: 0; notebook: no .ipynb |
| sqlalchemy | >=50 | a-luna/flask-api-tutorial | 74 | 2022-03-06 | excluded | README blocks: 0; notebook: no .ipynb |
| sqlalchemy | | | | | none | no repo qualified at stars>=50 either |
| pydantic | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (0 repos looked at) |
| pydantic | >=50 | codingforentrepreneurs/video-membership | 104 | 2021-12-22 | taken | README has 0 python blocks; first notebook has 12 code cells; taken URL https://github.com/codingforentrepreneurs/video-membership/blob/HEAD/nbs/Drop%20Database%20Table.ipynb |
| statsmodels | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (0 repos looked at) |
| statsmodels | >=50 | jseabold/statsmodels-tutorial | 58 | 2013-04-30 | taken | README unreadable; python blocks; first notebook has 26 code cells; taken URL https://github.com/jseabold/statsmodels-tutorial/blob/HEAD/contrasts.ipynb |
| node.js | >=200 | nswbmw/node-in-debugging | 6448 | 2021-09-02 | excluded | README has 0 javascript blocks |
| node.js | >=200 | dwyl/learn-travis | 1224 | 2022-03-24 | taken | README has 4 javascript blocks; taken URL https://github.com/dwyl/learn-travis |
| lodash | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (0 repos looked at) |
| lodash | >=50 | sanusanth/javascript-basic-program | 69 | 2021-01-10 | excluded | README has 0 javascript blocks |
| lodash | | | | | none | no repo qualified at stars>=50 either |
| typescript | >=200 | brunolemos/react-native-web-monorepo | 858 | 2021-04-03 | excluded | README has 0 typescript blocks |
| typescript | >=200 | esmadrider/deno-tutorial | 790 | 2021-07-22 | excluded | README has 0 typescript blocks |
| typescript | >=200 | joye61/typescript-tutorial | 536 | 2021-04-16 | excluded | README has 0 typescript blocks |
| typescript | >=200 | craftzdog/electron-markdown-editor-tutorial | 316 | 2022-02-14 | taken | README has 2 typescript blocks; taken URL https://github.com/craftzdog/electron-markdown-editor-tutorial |
| c programming | >=200 | umanovskis/baremetal-arm | 861 | 2021-05-07 | excluded | README has 0 c blocks |
| c programming | >=200 | swannodette/lt-cljs-tutorial | 858 | 2015-10-08 | excluded | README has 0 c blocks |
| c programming | >=200 | cirosantilli/cpp-cheat | 633 | 2022-08-16 | excluded | README has 0 c blocks |
| c programming | >=200 | BrianSidebotham/arm-tutorial-rpi | 616 | 2020-12-21 | excluded | README has 0 c blocks |
| c programming | >=200 | CrawfordGroup/ProgrammingProjects | 597 | 2022-12-30 | excluded | README has 0 c blocks |
| c programming | >=200 | fbkarsdorp/python-course | 427 | 2021-03-08 | excluded | README has 0 c blocks |
| c programming | >=200 | milaan9/06_Python_Object_Class | 320 | 2022-12-09 | excluded | README has 0 c blocks |
| c programming | >=200 | loliverhennigh/Computational-Fluid-Dynamics-Machine-Learning-Examples | 312 | 2019-09-12 | excluded | README has 0 c blocks |
| c programming | >=200 | keeshux/basic-blockchain-programming | 304 | 2022-04-14 | excluded | README has 0 c blocks |
| c programming | >=200 | petriw/Commodore64Programming | 299 | 2019-01-31 | excluded | README has 0 c blocks |
| c programming | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (10 repos looked at) |
| c programming | >=50 | umanovskis/baremetal-arm | 861 | 2021-05-07 | excluded | README has 0 c blocks |
| c programming | >=50 | swannodette/lt-cljs-tutorial | 858 | 2015-10-08 | excluded | README has 0 c blocks |
| c programming | >=50 | cirosantilli/cpp-cheat | 633 | 2022-08-16 | excluded | README has 0 c blocks |
| c programming | >=50 | BrianSidebotham/arm-tutorial-rpi | 616 | 2020-12-21 | excluded | README has 0 c blocks |
| c programming | >=50 | CrawfordGroup/ProgrammingProjects | 597 | 2022-12-30 | excluded | README has 0 c blocks |
| c programming | >=50 | fbkarsdorp/python-course | 427 | 2021-03-08 | excluded | README has 0 c blocks |
| c programming | >=50 | milaan9/06_Python_Object_Class | 320 | 2022-12-09 | excluded | README has 0 c blocks |
| c programming | >=50 | loliverhennigh/Computational-Fluid-Dynamics-Machine-Learning-Examples | 312 | 2019-09-12 | excluded | README has 0 c blocks |
| c programming | >=50 | keeshux/basic-blockchain-programming | 304 | 2022-04-14 | excluded | README has 0 c blocks |
| c programming | >=50 | petriw/Commodore64Programming | 299 | 2019-01-31 | excluded | README has 0 c blocks |
| c programming | | | | | none | no repo qualified at stars>=50 either |
| c++ | >=200 | ssloy/tinyraycaster | 2099 | 2019-02-20 | excluded | README has 0 cpp blocks |
| c++ | >=200 | SWPFlow/C-Project-Based-Tutorials | 1912 | 2018-04-09 | excluded | README has 0 cpp blocks |
| c++ | >=200 | UnnamedMoose/BasicOpenFOAMProgrammingTutorials | 1019 | 2021-08-05 | excluded | README has 0 cpp blocks |
| c++ | >=200 | AllentDan/LibtorchTutorials | 838 | 2021-11-02 | excluded | README has 0 cpp blocks |
| c++ | >=200 | landy22granatt/Kumpulan-Script-Termux | 778 | 2020-06-25 | excluded | README has 0 cpp blocks |
| c++ | >=200 | vasyop/miniC-hosting | 656 | 2022-08-19 | excluded | README has 0 cpp blocks |
| c++ | >=200 | cirosantilli/cpp-cheat | 633 | 2022-08-16 | excluded | README has 0 cpp blocks |
| c++ | >=200 | BrianSidebotham/arm-tutorial-rpi | 616 | 2020-12-21 | excluded | README has 0 cpp blocks |
| c++ | >=200 | Taoviqinvicible/Tools-termux | 613 | 2018-11-25 | excluded | README unreadable; cpp blocks |
| c++ | >=200 | CrawfordGroup/ProgrammingProjects | 597 | 2022-12-30 | excluded | README has 0 cpp blocks |
| c++ | >=50 | (rerun) | | | note | no repo qualified at stars>=200 (10 repos looked at) |
| c++ | >=50 | ssloy/tinyraycaster | 2099 | 2019-02-20 | excluded | README has 0 cpp blocks |
| c++ | >=50 | SWPFlow/C-Project-Based-Tutorials | 1912 | 2018-04-09 | excluded | README has 0 cpp blocks |
| c++ | >=50 | UnnamedMoose/BasicOpenFOAMProgrammingTutorials | 1019 | 2021-08-05 | excluded | README has 0 cpp blocks |
| c++ | >=50 | AllentDan/LibtorchTutorials | 838 | 2021-11-02 | excluded | README has 0 cpp blocks |
| c++ | >=50 | landy22granatt/Kumpulan-Script-Termux | 778 | 2020-06-25 | excluded | README has 0 cpp blocks |
| c++ | >=50 | vasyop/miniC-hosting | 656 | 2022-08-19 | excluded | README has 0 cpp blocks |
| c++ | >=50 | cirosantilli/cpp-cheat | 633 | 2022-08-16 | excluded | README has 0 cpp blocks |
| c++ | >=50 | BrianSidebotham/arm-tutorial-rpi | 616 | 2020-12-21 | excluded | README has 0 cpp blocks |
| c++ | >=50 | Taoviqinvicible/Tools-termux | 613 | 2018-11-25 | excluded | README unreadable; cpp blocks |
| c++ | >=50 | CrawfordGroup/ProgrammingProjects | 597 | 2022-12-30 | excluded | README has 0 cpp blocks |
| c++ | | | | | none | no repo qualified at stars>=50 either |

## Known limits

- Search results depend on the engine and the date. Another engine or day gives another list.
- Python is the largest share (46 of 67 entries) because it is WorksFr's main use. The rest is javascript 8, typescript 5, c 4 and cpp 4. By source: search 32, Stack Overflow 23, GitHub 12.
- C and C++ tutorials rarely depend on outside libraries, so few breaks are expected there.
- Code block counts are approximate and come from the fetch tool.
- Several taken pages are old university or course pages, because the rule does not judge age.
- A fetch that works today can fail later, and the reverse.
- Parts B and C pick old, popular material on purpose, so they say nothing about how often tutorials break in general. The plain LLM vs WorksFr comparison is unaffected, because both sides get the same broken steps.
- Part C notebook picks follow the literal rule: the first notebook in plain sorted path order, without `.ipynb_checkpoints/` copies. Some picks are not about the query topic, and some repos have no README code block that the counter can see.
