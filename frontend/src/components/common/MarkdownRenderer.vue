<template>
  <div class="markdown-body" ref="containerRef">
    <div v-html="renderedHtml"></div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted, h } from 'vue'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import javascript from 'highlight.js/lib/languages/javascript'
import typescript from 'highlight.js/lib/languages/typescript'
import java from 'highlight.js/lib/languages/java'
import python from 'highlight.js/lib/languages/python'
import xml from 'highlight.js/lib/languages/xml'
import jsonLang from 'highlight.js/lib/languages/json'
import css from 'highlight.js/lib/languages/css'
import sql from 'highlight.js/lib/languages/sql'
import bash from 'highlight.js/lib/languages/bash'
import { ElMessage } from 'element-plus'

// 注册高亮语言
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('java', java)
hljs.registerLanguage('python', python)
hljs.registerLanguage('xml', xml)
hljs.registerLanguage('json', jsonLang)
hljs.registerLanguage('css', css)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('bash', bash)

// 语言别名映射
const LANG_ALIASES: Record<string, string> = {
  js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
  py: 'python', sh: 'bash', shell: 'bash', yml: 'bash', yaml: 'bash',
  html: 'xml', vue: 'xml', svg: 'xml',
}

const props = withDefaults(defineProps<{
  content: string
}>(), {
  content: '',
})

const containerRef = ref<HTMLElement | null>(null)

// 创建 md 实例
const md = new MarkdownIt({
  html: false,
  linkify: true,
  typographer: true,
  breaks: true,
  highlight(str: string, lang: string): string {
    const resolvedLang = LANG_ALIASES[lang] || lang
    if (resolvedLang && hljs.getLanguage(resolvedLang)) {
      try {
        const highlighted = hljs.highlight(str, { language: resolvedLang }).value
        // 包装为带语言标签和复制按钮的代码块
        return `<div class="code-block-wrapper">
          <div class="code-block-header">
            <span class="code-lang">${lang || 'code'}</span>
            <button class="code-copy-btn" data-copy="${encodeURIComponent(str)}">复制</button>
          </div>
          <pre class="hljs"><code>${highlighted}</code></pre>
        </div>`
      } catch {
        // fall through
      }
    }
    const escaped = md.utils.escapeHtml(str)
    return `<div class="code-block-wrapper">
      <div class="code-block-header">
        <span class="code-lang">${lang || 'code'}</span>
        <button class="code-copy-btn" data-copy="${encodeURIComponent(str)}">复制</button>
      </div>
      <pre class="hljs"><code>${escaped}</code></pre>
    </div>`
  },
})

const renderedHtml = computed(() => {
  if (!props.content) return ''
  return md.render(props.content)
})

// 处理复制按钮点击（事件委托）
function handleClick(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (target.classList.contains('code-copy-btn')) {
    const encoded = target.getAttribute('data-copy') || ''
    try {
      const text = decodeURIComponent(encoded)
      navigator.clipboard.writeText(text).then(() => {
        ElMessage.success({ message: '已复制', duration: 1500 })
        target.textContent = '已复制'
        setTimeout(() => { target.textContent = '复制' }, 1500)
      })
    } catch {
      ElMessage.error('复制失败')
    }
  }
}

onMounted(() => {
  containerRef.value?.addEventListener('click', handleClick)
})

// ★ B26 修复：删除 onUpdated 中重复的 removeEventListener + addEventListener。
// 旧代码流式输出时 MarkdownRenderer 频繁更新（每 chunk 一次），导致大量无谓的
// add/remove 调用。addEventListener 同函数同类型本就幂等，无需在 onUpdated 重复绑定。
// 只在 onUnmounted 解绑，避免内存泄漏。

onUnmounted(() => {
  containerRef.value?.removeEventListener('click', handleClick)
})
</script>

<style scoped>
.markdown-body {
  font-size: var(--text-sm, 14px);
  line-height: 1.7;
  color: var(--color-text-primary, #f0f0f5);
  word-break: break-word;
}

.markdown-body :deep(p) {
  margin: 0.5em 0;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4),
.markdown-body :deep(h5),
.markdown-body :deep(h6) {
  margin: 1em 0 0.5em;
  font-weight: 600;
  color: var(--color-text-primary, #f0f0f5);
}

.markdown-body :deep(h1) { font-size: 1.5em; }
.markdown-body :deep(h2) { font-size: 1.3em; }
.markdown-body :deep(h3) { font-size: 1.15em; }
.markdown-body :deep(h4) { font-size: 1em; }

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0.5em 0;
  padding-left: 1.5em;
}

.markdown-body :deep(li) {
  margin: 0.25em 0;
}

.markdown-body :deep(blockquote) {
  margin: 0.75em 0;
  padding: 0.5em 1em;
  border-left: 3px solid var(--color-accent, #6366f1);
  background: var(--color-surface-hover, rgba(255,255,255,0.03));
  color: var(--color-text-secondary, #8b8b9e);
}

.markdown-body :deep(a) {
  color: var(--color-accent, #6366f1);
  text-decoration: none;
}

.markdown-body :deep(a:hover) {
  text-decoration: underline;
}

.markdown-body :deep(strong) {
  font-weight: 600;
  color: var(--color-text-primary, #f0f0f5);
}

.markdown-body :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0.75em 0;
  font-size: 0.9em;
}

.markdown-body :deep(th),
.markdown-body :deep(td) {
  padding: 0.5em 0.75em;
  border: 1px solid var(--color-border, rgba(255,255,255,0.08));
  text-align: left;
}

.markdown-body :deep(th) {
  background: var(--color-surface-hover, rgba(255,255,255,0.04));
  font-weight: 600;
}

/* 代码块容器 */
.markdown-body :deep(.code-block-wrapper) {
  margin: 0.75em 0;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--color-border, rgba(255,255,255,0.08));
  background: #0d1117;
}

.markdown-body :deep(.code-block-header) {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 12px;
  background: rgba(255,255,255,0.04);
  border-bottom: 1px solid var(--color-border, rgba(255,255,255,0.08));
}

.markdown-body :deep(.code-lang) {
  font-size: 11px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--color-text-tertiary, #5e5e72);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.markdown-body :deep(.code-copy-btn) {
  font-size: 11px;
  padding: 2px 8px;
  background: none;
  border: 1px solid var(--color-border, rgba(255,255,255,0.1));
  border-radius: 4px;
  color: var(--color-text-secondary, #8b8b9e);
  cursor: pointer;
  transition: all 0.15s;
}

.markdown-body :deep(.code-copy-btn:hover) {
  background: var(--color-accent-subtle, rgba(99,102,241,0.1));
  color: var(--color-accent, #6366f1);
  border-color: var(--color-accent, #6366f1);
}

.markdown-body :deep(.code-block-wrapper pre) {
  margin: 0;
  padding: 12px 16px;
  overflow-x: auto;
  font-family: 'JetBrains Mono', 'Fira Code', monospace;
  font-size: 13px;
  line-height: 1.6;
}

.markdown-body :deep(.code-block-wrapper code) {
  background: none;
  padding: 0;
  color: #e6edf3;
}

/* 行内代码 */
.markdown-body :deep(code:not(.hljs code)) {
  padding: 2px 6px;
  background: var(--color-surface-hover, rgba(255,255,255,0.06));
  border-radius: 4px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.88em;
  color: var(--color-accent, #6366f1);
}

.markdown-body :deep(hr) {
  border: none;
  border-top: 1px solid var(--color-border, rgba(255,255,255,0.08));
  margin: 1em 0;
}
</style>
