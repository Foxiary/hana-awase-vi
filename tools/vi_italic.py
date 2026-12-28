"""Italics in the Vietnamese text.

The game draws {,text} in italics. A translation uses the same code around the Vietnamese words,
with any spacing; safe() writes it the way the game can lay out:

- The game never starts a new line inside one {,...}, so a paragraph that starts in italics is
  written word by word.
- That must not be done after upright words: when several {,...} in a row do not fit the line, the
  game goes back to the last upright space again and again and hangs. There the text is one {,...},
  and has to fit one line of any text box.
- As in the English script a space follows each }, for the slant.
"""
import re

CODE = re.compile(r'\{,([^{}]*)\}( *)')
LONGEST = 40        # letters in italics after upright words
PAIRS = {'"': '"', '“': '”', '(': ')', '[': ']'}
PLAYER, PLAYER_MARK = '**AA', '\ue000'      # the player's name; its asterisks are not drawn


class BadCode(ValueError):
    pass


def letter(c):
    return c.isalnum() or c == PLAYER_MARK


def read(line):
    """-> (the text without the code, [is this character in italics])"""
    text, italic, at = '', [], 0
    for m in CODE.finditer(line):
        before = line[at:m.start()]
        # one space only belongs to the code before punctuation or the second * of a pair
        after = line[m.end():]
        second = after.startswith('*') and (text + before + m[1]).count('*') % 2
        code = len(m[2]) == 1 and (second or re.match(r'[.,!?…:;~)\]"”]+([ *\n^]|$)|[\n^]', after))
        space = ' ' if m[2] and after and not code else ''
        text += before + m[1] + space
        italic += [False] * len(before) + [True] * len(m[1]) + [False] * len(space)
        at = m.end()
    text += line[at:]
    italic += [False] * (len(line) - at)
    if re.search(r'[{}]', re.sub(r'\$\{\w+\}', '', text)):
        raise BadCode(line)
    return text, italic


def runs(text, italic):
    """-> [(start, end)] of the parts of `text` in italics, with the punctuation that goes with them"""
    italic = [i and c not in '*\n^' for i, c in zip(italic, text)]
    out = []
    for m in re.finditer('1+', ''.join('01'[i] for i in italic)):
        start, end = m.span()
        while start < end and text[start] == ' ':
            start += 1
        while end > start and text[end - 1] == ' ':
            end -= 1
        if not any(map(letter, text[start:end])):
            continue
        # punctuation right after it, so that it cannot start a line of its own
        last = end
        while end < len(text) and not letter(text[end]) and text[end] not in ' \n^*{$':
            end += 1
        if start and PAIRS.get(text[start - 1], '\n') in text[last:end]:
            start -= 1
        if out and not text[out[-1][1]:start].strip(' '):
            start = out.pop()[0]
        # only punctuation before it in the paragraph: with a space, or before a long part, the
        # game would go back to it as to an upright word
        lead = re.split(r'[\n^]', text[:start])[-1]
        if not any(map(letter, lead)) and (' ' in lead or end - start > LONGEST):
            start -= len(lead.lstrip(' '))
        out.append((start, end))
    return out


def safe(line):
    """-> (`line` with its italics as the game can lay them out, [parts too long to be in italics])"""
    text, italic = read(line.replace(PLAYER, PLAYER_MARK))
    out, at, too_long = '', 0, []
    for start, end in runs(text, italic):
        out += text[at:start]
        part = text[start:end]
        if not re.split(r'[\n^]', out)[-1].strip(' '):
            out += ''.join('{,%s} ' % word for word in part.split())
        elif len(part) <= LONGEST:
            out += '{,%s} ' % part
        else:
            out += part
            too_long.append(part.replace(PLAYER_MARK, PLAYER))
        at = end
    return (out + text[at:]).replace(PLAYER_MARK, PLAYER), too_long
