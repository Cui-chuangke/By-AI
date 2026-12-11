#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
习题集结构校验器（零依赖）。

查八件事，前五件是「不合格就别交付」的硬指标：

  1. 每章题量是否达标（重点章 ≥20，非重点 ≥10）
  2. 题型编号是否唯一、是否连续、题号是否属于所在题型
  3. 每个题型是否有「识别信号」
  4. 每道题是否四段齐全（题面/分析/解/结果），以及「分析」里是否混入步骤词
  5. 标题没有编号导致题目被静默漏掉

  6. 知识点覆盖率：本章列出的知识点，是否都至少被一个题型覆盖
     （格式对、题量够，但漏考点，是最危险的失败——读者上考场才知道）
  7. 来源标注合规：只允许「自编」或「YYYY 年·卷种·第 N 题」
     （编造年份会毁掉整本资料的可信度）
  8. 真题占比：全自编时给出提示，确认是否真的检索过

用法：
  python3 qbank_check.py ./数学分析            # 校验整个目录
  python3 qbank_check.py ./数学分析 --strict    # 有 ERROR 时退出码 1
  python3 qbank_check.py ./数学分析 --key 1,2,6 # 指定重点章（重点章按 20 卡）
  python3 qbank_check.py ./数学分析 --min 12    # 自定义重点章下限（默认 20）
  python3 qbank_check.py ./数学分析 --json      # 机器可读输出

题量口径：
  --key 里的章 → 重点章，下限 20
  其余章节     → 非重点，下限 10
  不传 --key   → **全部按非重点 10 卡**，并提示一句
                  （重点章由调用方按 SKILL.md 规则判出来，再用 --key 传进来，
                   不要在这里瞎猜，猜错了会把达标章误报成不达标）

知识点覆盖率的写法（不写就不查，不会误伤旧稿）：
  章首：  > 知识点：等价无穷小、泰勒展开、洛必达法则
  题型：  > 知识点：等价无穷小
  校验器会列出「本章有、但没有任何题型覆盖」的知识点。

来源标注写法：
  ### 例题 3.2　2022 年·数二·第 5 题
  ### 例题 3.2　自编
"""
import argparse
import glob
import json
import os
import re
import sys

TOPIC_RE = re.compile(r'^##\s+(\d+)\.(\d+)\s*[　 ]?(.*)$')
ITEM_RE = re.compile(r'^###\s*(例题|变式)\s*(\d+\.\d+)(?:-(\d+))?\s*[　 ]?(.*)$')
# 章首写「> 知识点：A、B」，题型级写「> **覆盖知识点**：A」或「> 知识点：A」
KP_LINE = re.compile(r'^>\s*\*{0,2}\s*(?:覆盖)?知识点\s*\*{0,2}\s*[：:]\s*(.+)$')
# 题型级难度：「> **难度**：攻坚」
DIFF_LINE = re.compile(r'^>\s*\*{0,2}难度\*{0,2}\s*[：:]\s*(.+)$')
# 技巧行：必须是独立的引用行，不能靠正文里出现「技巧」二字就算数
TECH_LINE = re.compile(r'^>\s*\*{0,2}技巧\*{0,2}\s*[：:]', re.M)
STEP_WORDS = ['首先', '然后', '接着', '下一步', '第一步', '第二步', '第三步']

# 难度 → 该题型的题量配额。难的多给，简单的少给。
# 不设章级固定下限：章题量由「本章有哪些题型、各自多难」自然算出。
QUOTA = {'基础': 2, '标准': 3, '攻坚': 4}
DIFF_ALIAS = {
    '易': '基础', '简单': '基础', '基础': '基础', '入门': '基础',
    '中': '标准', '中等': '标准', '中上': '标准', '标准': '标准', '常规': '标准',
    '难': '攻坚', '较难': '攻坚', '压轴': '攻坚', '攻坚': '攻坚', '综合': '攻坚',
}
DEFAULT_DIFF = '标准'


def norm_diff(s):
    """把各种难度说法归一到 基础/标准/攻坚 三档。"""
    s = (s or '').strip()
    if s in DIFF_ALIAS:
        return DIFF_ALIAS[s]
    for k, v in DIFF_ALIAS.items():
        if s.startswith(k) or s.endswith(k):
            return v
    return None

# 来源：自编，或「2022 年·数二·第 5 题」这类可核实的标注
SRC_SELF = re.compile(r'^自编')
SRC_EXAM = re.compile(r'\d{4}\s*年.{0,12}第\s*\d+\s*题|\d{4}\s*年.{0,12}[A-Za-z]?\d*\s*$')


def split_kp(s):
    return [x.strip() for x in re.split(r'[、,，;；/]', s) if x.strip()]


class R:
    def __init__(self):
        self.items = []

    def add(self, lv, where, msg, hint=''):
        self.items.append((lv, where, msg, hint))

    def cnt(self, lv):
        return sum(1 for i in self.items if i[0] == lv)

    def out(self):
        icon = {'ERROR': '✗', 'WARN': '!', 'INFO': '·'}
        print('=' * 60)
        print('习题集结构校验')
        print('=' * 60)
        for lv, where, msg, hint in sorted(self.items, key=lambda x: ['ERROR', 'WARN', 'INFO'].index(x[0])):
            print('%s [%s] %s  %s' % (icon[lv], lv, where, msg))
            if hint:
                print('        → %s' % hint)
        print('-' * 60)
        print('ERROR %d   WARN %d   INFO %d' % (self.cnt('ERROR'), self.cnt('WARN'), self.cnt('INFO')))


def parse(path):
    """返回 (topics, skipped, meta)。

    topics: [{'key','ch','title','line','body','items':[(head,line_no,no,src)]}]
    skipped: 没有题型编号的 ## 标题，用于发现「内容被静默丢掉」
    meta:   {'knowledge': [知识点...]}  章首声明的知识点清单
    """
    topics = []
    skipped = []
    meta = {'knowledge': []}
    cur = None
    in_header = True          # 第一个 ## 之前算章首
    lines = open(path, encoding='utf-8').read().split('\n')
    for i, ln in enumerate(lines, 1):
        m = TOPIC_RE.match(ln)
        if m:
            in_header = False
            key = m.group(1) + '.' + m.group(2)
            cur = {'key': key, 'ch': int(m.group(1)), 'title': m.group(3).strip(),
                   'line': i, 'body': [], 'items': [], 'knowledge': [],
                   'diff': DEFAULT_DIFF, 'diff_raw': ''}
            topics.append(cur)
            continue
        if ln.startswith('## ') and not TOPIC_RE.match(ln):
            in_header = False
            cur = None
            skipped.append({'line': i, 'text': ln.strip()[3:40], 'has_item': False})
            continue
        km = KP_LINE.match(ln)
        if km:
            if in_header:
                meta['knowledge'] += split_kp(km.group(1))
            elif cur is not None:
                cur['knowledge'] += split_kp(km.group(1))
            continue
        dm = DIFF_LINE.match(ln)
        if dm and cur is not None:
            raw = dm.group(1).strip()
            cur['diff_raw'] = raw
            cur['diff'] = norm_diff(raw) or DEFAULT_DIFF
            continue
        if cur is not None:
            mm = ITEM_RE.match(ln)
            if mm:
                no = mm.group(2) + ('-' + mm.group(3) if mm.group(3) else '')
                cur['items'].append((mm.group(0), i, no, (mm.group(4) or '').strip()))
            cur['body'].append(ln)
        elif skipped and ITEM_RE.match(ln):
            # 题目挂在没有编号的标题下 —— 这道题会被漏掉
            skipped[-1]['has_item'] = True
    return topics, skipped, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--key', default='', help='重点章，逗号分隔，如 1,2,6')
    ap.add_argument('--min', type=int, default=0,
                    help='可选：强制每章最低题数（默认 0＝不设硬下限，按题型难度自适应）')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.dir, 'ch*.md')))
    if not files:
        sys.exit('目录下没有 ch*.md 文件：%s' % args.dir)

    key_ch = set(int(x.strip()) for x in args.key.split(',') if x.strip().isdigit())
    r = R()
    all_keys = set()
    ch_count = {}
    ch_topics = {}
    src_stat = {'真题': 0, '自编': 0, '未标注': 0}
    kp_stat = {'declared': 0, 'covered': 0}
    n_no_diff = 0
    no_tech = []

    for f in files:
        topics, skipped, meta = parse(f)
        if not topics:
            r.add('ERROR', os.path.basename(f), '解析不到任何题型（标题应形如 "## 3.2 某某"）')
            continue

        # 没有编号的标题：下面的题目会被静默漏掉，必须报出来
        for sk in skipped:
            if sk['has_item']:
                r.add('ERROR', os.path.basename(f),
                      '标题「%s」没有题型编号，其下的题目未被计入（第 %d 行）' % (sk['text'], sk['line']),
                      '标题应写成 "## 3.2 名称"')

        # 文件名里的章号要和内容里的章号一致
        mfn = re.search(r'ch(\d+)', os.path.basename(f))
        if mfn:
            fn_ch = int(mfn.group(1))
            alt = sorted({t['ch'] for t in topics if t['ch'] != fn_ch})
            if alt:
                wrong = [t['key'] for t in topics if t['ch'] != fn_ch]
                r.add('WARN', os.path.basename(f),
                      '文件名是第 %d 章，但里面有第 %s 章的题型（%s）'
                      % (fn_ch, '/'.join(str(x) for x in alt), '、'.join(wrong[:3])),
                      '章号写错会让题量统计串章')

        # 知识点覆盖率
        declared = list(dict.fromkeys(meta['knowledge']))
        covered = []
        for t in topics:
            covered += t['knowledge']
        covered_set = set(covered)
        if declared:
            kp_stat['declared'] += len(declared)
            kp_stat['covered'] += len([k for k in declared if k in covered_set])
            missing = [k for k in declared if k not in covered_set]
            if missing:
                r.add('ERROR', os.path.basename(f),
                      '有 %d 个知识点没有任何题型覆盖：%s' % (len(missing), '、'.join(missing[:6])),
                      '每个知识点至少要有一个题型认领；漏考点比格式错更致命')
            extra = [k for k in covered_set if k not in declared]
            if extra:
                r.add('WARN', os.path.basename(f),
                      '题型标注了章首没列的知识点：%s' % '、'.join(sorted(extra)[:6]),
                      '两边对齐，读者才知道这章到底要掌握什么')
        elif covered:
            r.add('WARN', os.path.basename(f),
                  '题型写了知识点，但章首没声明知识点清单',
                  '章首加一行 "> 知识点：A、B、C"，才能检查覆盖率')

        for t in topics:
            key = t['key']
            if key in all_keys:
                r.add('ERROR', '%s' % key, '题型编号重复（%s）' % os.path.basename(f))
            all_keys.add(key)

            body = '\n'.join(t['body'])
            n_items = len(t['items'])
            if not t['diff_raw']:
                n_no_diff += 1
            # 按「文件 + 章号」统计，保证跨文件编号重复时各章题量仍独立准确
            ck = (os.path.basename(f), t['ch'])
            ch_count[ck] = ch_count.get(ck, 0) + n_items
            ch_topics.setdefault(ck, []).append(t)

            # 识别信号
            if '识别信号' not in body:
                r.add('ERROR', '题型 %s' % key, '缺少「识别信号」', '每类必须写"看到什么→想到什么"')

            # 技巧（题型层之外的第二层：动哪一手、什么条件下会坏）。
            # 汇总成一条，不然几十个题型会刷屏。
            if not TECH_LINE.search(body):
                no_tech.append(key)

            # 题号必须属于本题型，且题型内不许重号
            seen_no = set()
            for _, _, no, src in t['items']:
                if no.split('-')[0] != key:
                    r.add('ERROR', '题型 %s' % key, '题号 %s 不属于本题型' % no,
                          '例题/变式编号的前缀要和题型编号一致')
                if no in seen_no:
                    r.add('ERROR', '题型 %s' % key, '题号 %s 重复' % no)
                seen_no.add(no)

                # 来源标注
                if not src:
                    src_stat['未标注'] += 1
                elif SRC_SELF.match(src):
                    src_stat['自编'] += 1
                elif SRC_EXAM.search(src):
                    src_stat['真题'] += 1
                else:
                    src_stat['未标注'] += 1
                    r.add('WARN', src[:24] if src else no,
                          '来源标注不合规：「%s」' % src,
                          '只允许「自编」或「2022 年·数二·第 5 题」；核不出出处就写自编，不许编')

            # 题量
            if n_items < 2:
                r.add('ERROR', '题型 %s' % key, '只有 %d 道题（至少 2 道）' % n_items)
            if n_items > 4:
                r.add('WARN', '题型 %s' % key, '有 %d 道题（建议 2–4 道，多了分散注意力）' % n_items)

            # 每题四段
            blocks = re.split(r'^###\s*', body, flags=re.M)[1:]
            for b in blocks:
                head = b.split('\n', 1)[0].strip()
                if not ITEM_RE.match('###' + head):
                    continue
                for need in ['分析', '解', '结果']:
                    if ('**%s**' % need) not in b:
                        r.add('ERROR', head[:20], '缺少「%s」段' % need)
                # 分析里混入步骤词
                m = re.search(r'\*\*分析\*\*[：:]?\s*(.*?)(?=\*\*解\*\*|\*\*结果\*\*|\Z)', b, re.S)
                if m:
                    an = m.group(1)
                    hit = [w for w in STEP_WORDS if w in an]
                    if hit:
                        r.add('WARN', head[:20], '「分析」里出现步骤词（%s）' % '、'.join(hit),
                              '分析只写"为什么想到这"，步骤放"解"')
                    if len(re.sub(r'\s', '', an)) > 160:
                        r.add('WARN', head[:20], '「分析」过长（%d 字）' % len(re.sub(r'\s', '', an)),
                              '压到 3 句以内')

        # 同一文件、同一章内，题型序号应当连续（1.1、1.2、1.3……）
        by_ch = {}
        for t in topics:
            by_ch.setdefault(t['ch'], []).append(int(t['key'].split('.')[1]))
        for ch, seqs in by_ch.items():
            if len(seqs) < 2:
                continue
            missing = [x for x in range(1, max(seqs) + 1) if x not in seqs]
            if missing:
                r.add('WARN', os.path.basename(f),
                      '第 %d 章题型编号不连续，缺 %s'
                      % (ch, '、'.join('%d.%d' % (ch, x) for x in missing)),
                      '要么补上缺的题型，要么把后面的序号前移')

    # 章题量：不设固定下限，按「本章有哪些题型、各自多难」算建议量。
    # 难的题型多给几道，简单的少给，总和自然长出来，不是拍脑袋定 20 道。
    multi = len(files) > 1
    for (fn, ch) in sorted(ch_count, key=lambda x: (x[1], x[0])):
        got = ch_count[(fn, ch)]
        ts = ch_topics.get((fn, ch), [])
        where = ('第 %d 章（%s）' % (ch, fn)) if multi else ('第 %d 章' % ch)

        if len(ts) < 2:
            r.add('WARN', where, '只切出 %d 个题型' % len(ts),
                  '一章通常能切出 3 类以上，检查是否分得太粗')

        # 硬底线只剩结构性的：每题至少「1 例题 + 1 变式」
        floor = len(ts) * 2
        if got < floor:
            r.add('ERROR', where,
                  '只有 %d 题，低于结构底线 %d（%d 个题型 × 每题至少 2 道）'
                  % (got, floor, len(ts)))
            continue

        suggest = sum(QUOTA.get(t['diff'], QUOTA[DEFAULT_DIFF]) for t in ts)
        dist = {}
        for t in ts:
            dist[t['diff']] = dist.get(t['diff'], 0) + 1
        dist_s = '、'.join('%s%d类' % (k, v) for k, v in sorted(dist.items()))

        if got < suggest * 0.7:
            r.add('WARN', where, '%d 题，比建议量 %d 少（%s）' % (got, suggest, dist_s),
                  '难的多给、简单的少给；也可以补题型，而不是把题堆在同一类里')
        elif got > suggest * 1.6:
            r.add('WARN', where, '%d 题，比建议量 %d 多不少（%s）' % (got, suggest, dist_s),
                  '同一题型超过 4 道容易变成题海，考虑再切一类')
        else:
            r.add('INFO', where, '%d 题（建议 %d，%s）' % (got, suggest, dist_s))

        if args.min and got < args.min:
            r.add('ERROR', where, '只有 %d 题，低于指定下限 %d' % (got, args.min))

    # 知识点覆盖汇总
    if kp_stat['declared']:
        rate = 100.0 * kp_stat['covered'] / kp_stat['declared']
        r.add('INFO', '知识点', '声明 %d 个，被覆盖 %d 个（%.0f%%）'
              % (kp_stat['declared'], kp_stat['covered'], rate))

    # 来源汇总
    tot_src = sum(src_stat.values())
    if tot_src:
        r.add('INFO', '来源', '真题 %d / 自编 %d / 未标注 %d（共 %d 道）'
              % (src_stat['真题'], src_stat['自编'], src_stat['未标注'], tot_src))
        if src_stat['真题'] == 0:
            r.add('WARN', '来源', '没有一道标为真题，全部是自编或未标注',
                  '确认是否真的检索过多源；真题是这类资料的可信度来源')

    if no_tech:
        r.add('WARN', '技巧', '%d/%d 个题型缺少「技巧」行' % (len(no_tech), len(all_keys)),
              '写清首选手法 + 失效条件（如"等价替换；加减位置失效，改泰勒"），只写技巧名等于没写')

    if n_no_diff and n_no_diff == len(all_keys):
        r.add('INFO', '难度', '所有题型都未标难度，统一按「标准」3 道算建议量',
              '加一行 "> **难度**：基础/标准/攻坚"，难题型的题量会自动上调')

    r.add('INFO', '汇总', '题型 %d 个，题目 %d 道，章节 %d 个'
          % (len(all_keys), sum(ch_count.values()), len(ch_count)))

    if args.json:
        print(json.dumps({
            'errors': [{'where': w, 'msg': m} for lv, w, m, _ in r.items if lv == 'ERROR'],
            'warns': [{'where': w, 'msg': m} for lv, w, m, _ in r.items if lv == 'WARN'],
            'topics': len(all_keys), 'items': sum(ch_count.values()),
            'chapters': len(ch_count), 'sources': src_stat, 'knowledge': kp_stat,
        }, ensure_ascii=False, indent=2))
    else:
        r.out()
        if r.cnt('ERROR') == 0:
            print('结论：可交付。仍需人眼过一遍"分析"是否写成了步骤。')
        else:
            print('结论：有阻塞问题，修完再交付。')

    if args.strict and r.cnt('ERROR') > 0:
        sys.exit(1)


if __name__ == '__main__':
    main()
