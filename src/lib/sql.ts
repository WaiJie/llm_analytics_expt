/**
 * Light SQL pretty printer for the tool trace: one clause per line
 * (SELECT, FROM, WHERE, JOIN, GROUP BY, ...) and one select-list item per line.
 * Quote-aware, and only formats at the top level so subqueries stay intact.
 */

const CLAUSE =
  /\b(SELECT|FROM|WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT|OFFSET|UNION(?:\s+ALL)?|(?:LEFT|RIGHT|INNER|FULL|CROSS)?\s*(?:OUTER\s+)?JOIN)\b/gi

/** Same length as the input, with quoted regions and comments blanked out. */
function mask(sql: string): string {
  const out: string[] = []
  let quote: string | null = null
  let index = 0
  while (index < sql.length) {
    const char = sql[index]
    if (quote) {
      out.push(' ')
      if (char === quote) {
        if (quote !== '`' && sql[index + 1] === quote) {
          out.push(' ')
          index += 2
          continue
        }
        quote = null
      }
    } else if (char === "'" || char === '"' || char === '`') {
      quote = char
      out.push(' ')
    } else if (sql.startsWith('--', index)) {
      const end = sql.indexOf('\n', index)
      const stop = end === -1 ? sql.length : end
      out.push(' '.repeat(stop - index))
      index = stop
      continue
    } else if (sql.startsWith('/*', index)) {
      const end = sql.indexOf('*/', index + 2)
      const stop = end === -1 ? sql.length : end + 2
      out.push(' '.repeat(stop - index))
      index = stop
      continue
    } else {
      out.push(char)
    }
    index += 1
  }
  return out.join('')
}

/** Collapse whitespace outside quotes to single spaces; drop nothing else. */
function collapse(sql: string): string {
  let result = ''
  let quote: string | null = null
  let pendingSpace = false
  for (let index = 0; index < sql.length; index += 1) {
    const char = sql[index]
    if (quote) {
      result += char
      if (char === quote) {
        if (quote !== '`' && sql[index + 1] === quote) {
          result += sql[index + 1]
          index += 1
        } else {
          quote = null
        }
      }
      continue
    }
    if (char === "'" || char === '"' || char === '`') {
      if (pendingSpace && result) result += ' '
      pendingSpace = false
      quote = char
      result += char
    } else if (/\s/.test(char)) {
      pendingSpace = true
    } else {
      if (pendingSpace && result) result += ' '
      pendingSpace = false
      result += char
    }
  }
  return result.trim()
}

export function formatSql(sql: string): string {
  const source = collapse(sql)
  if (!source) return source
  const masked = mask(source)

  const depthAt: number[] = []
  let depth = 0
  for (let index = 0; index < masked.length; index += 1) {
    depthAt[index] = depth
    if (masked[index] === '(') depth += 1
    else if (masked[index] === ')') depth = Math.max(0, depth - 1)
  }

  const insertions: { at: number; text: string }[] = []
  const clauses: { start: number; end: number; keyword: string }[] = []
  CLAUSE.lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = CLAUSE.exec(masked)) !== null) {
    const raw = match[0]
    const start = match.index + (raw.length - raw.trimStart().length)
    const end = start + raw.trim().length
    clauses.push({ start, end, keyword: raw.trim() })
    if (depthAt[start] === 0 && start > 0) {
      insertions.push({ at: start, text: '\n' })
    }
  }

  // Break list items (select list, GROUP BY, ORDER BY) onto aligned lines.
  for (const [index, clause] of clauses.entries()) {
    const keyword = clause.keyword.toUpperCase().replace(/\s+/g, ' ')
    if (keyword !== 'SELECT' && keyword !== 'GROUP BY' && keyword !== 'ORDER BY') continue
    const next = clauses[index + 1]
    const stop = next ? next.start : masked.length
    const indent = `${keyword} `.length
    for (let pos = clause.end; pos < stop; pos += 1) {
      if (masked[pos] !== ',' || depthAt[pos] !== 0) continue
      const after = masked[pos + 1] === ' ' ? pos + 2 : pos + 1
      insertions.push({ at: after, text: `\n${' '.repeat(indent)}` })
    }
  }

  insertions.sort((a, b) => b.at - a.at)
  let result = source
  for (const insertion of insertions) {
    result = result.slice(0, insertion.at) + insertion.text + result.slice(insertion.at)
  }
  // Drop the space the original text had before a clause break.
  return result.replace(/[ \t]+\n/g, '\n')
}
