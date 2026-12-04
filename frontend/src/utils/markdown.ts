import DOMPurify from 'dompurify'
import katex from 'katex'
import MarkdownIt from 'markdown-it'
import texmath from 'markdown-it-texmath'

const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
}).use(texmath, {
  engine: katex,
  delimiters: ['dollars'],
  katexOptions: { throwOnError: false },
})

/** LLMs often emit \( \) / \[ \]; convert to $ / $$ for texmath. */
function normalizeMath(source: string): string {
  return source
    .replace(/\\\[([\s\S]+?)\\\]/g, (_m, body: string) => `\n$$\n${body}\n$$\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_m, body: string) => `$${body}$`)
}

/** Render assistant markdown + LaTeX to sanitized HTML. */
export function renderMarkdown(source: string): string {
  return DOMPurify.sanitize(md.render(normalizeMath(source)), { ADD_TAGS: ['eq'] })
}
