%% unito26exam -- class for the examination papers of `Python for Finance'.
%% Copied from unito26questions.cls and edited: weights, choices labelled (A) to (F),
%% and a key written from the counter.
%% This file owns the whole preamble: content files carry none.
\LoadClass[11pt,oneside,a4paper]{article}

\makeatletter
\def\input@path{{./}{./sections/}}
\makeatother

%% TEXT ENCODING %%
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage[english]{babel}
\usepackage{mathpazo}
%% COLOR %%
\usepackage[table]{xcolor}
%% MARGINS %%
\usepackage[margin=2.20cm, headheight=14pt]{geometry}
%% AMS %%
\usepackage{amsmath}
\usepackage{amsthm}
\usepackage{amsfonts}
\usepackage{amssymb}
\usepackage{mathrsfs}
\usepackage{xfrac}
\usepackage{mathtools}
%% TABLES AND LISTS %%
\usepackage{booktabs, longtable, array, multirow, upquote, needspace}
\usepackage[inline]{enumitem}
\usepackage{fancyhdr}
\usepackage{lastpage}
\sloppy

\setlength{\parskip}{6pt}
\setlength{\parindent}{0pt}

%% PAGE STYLE %%
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0.4pt}
\fancyhead[L]{Python for Finance --- Examination}
\fancyfoot[C]{Page \thepage\ of \pageref{LastPage}}
\fancypagestyle{plain}{}

%% CHOICES %%
% The six choices are labelled (A) to (F).
\makeatletter
\newcommand{\exam@choicelabel}[1]{(\@Alph{#1})}
\newlist{choices}{enumerate}{1}
\newcommand{\examchoice}[1]{\exam@choicelabel{\value{#1}}}
\AddEnumerateCounter{\examchoice}{\exam@choicelabel}{(D)}
\setlist[choices]{label=\examchoice*, itemsep=2pt, topsep=4pt,
  leftmargin=2.5em}

%% QUESTIONS %%
% Questions are numbered through the paper, and a question is never broken across pages.
% \begin{question}{<weight>} prints the weight beside the number;
% exactly one choice is written \correctchoice.
% At \end{question} the row of the key is written to \jobname.key:
% its letter is the letter the right choice is printed with, and is never typed.
\newcounter{question}
\newcounter{exam@marks}
\let\exam@key\relax
\newwrite\exam@keyfile
\AtBeginDocument{\immediate\openout\exam@keyfile=\jobname.key}
\AtEndDocument{\immediate\closeout\exam@keyfile}
\newenvironment{question}[1]{%
  \par\addvspace{14pt}%
  \needspace{8\baselineskip}%
  \refstepcounter{question}%
  \addtocounter{exam@marks}{#1}%
  \global\let\exam@key\relax
  \noindent\begin{minipage}{\linewidth}%
  \setlength{\parskip}{6pt}%
  \textbf{Question~\thequestion}\hfill
  \textit{#1 marks}\par\nobreak
}{%
  \ifx\exam@key\relax
    \ClassError{unito26exam}{Question \thequestion\space has no correct choice}{}%
  \fi
  \end{minipage}%
  \immediate\write\exam@keyfile{\thequestion\space\exam@key}%
  \par
}
\newcommand{\choice}{\item}
\newcommand{\correctchoice}{%
  \item
  \ifx\exam@key\relax\else
    \ClassError{unito26exam}{Question \thequestion\space has two correct choices}{}%
  \fi
  \xdef\exam@key{\@Alph{\value{choicesi}}}%
}
\AtEndDocument{%
  \ifnum\value{question}>0
    \ifnum\value{exam@marks}=100\else
      \ClassWarningNoLine{unito26exam}{The weights sum to \arabic{exam@marks}, not 100}%
    \fi
  \fi}

%% THE COMMON PART %%
% \commoncode{<file>}{<block>} prints the lines of <file> between `# <block>' and `# </block>',
% numbered as they are numbered in the file, so that a question names a line by its number.
% \sessiondir is the directory of common.py and configurations.py, relative to the build.
\newcommand{\sessiondir}{..}
\newcommand{\setsessiondir}[1]{\renewcommand{\sessiondir}{#1}}
\newcommand{\commoncode}[2]{%
  \lstinputlisting[linerange=#2-/#2, rangeprefix=\#\ <, rangesuffix=>,
    includerangemarker=false, numbers=left]{\sessiondir/#1}}
\makeatother
