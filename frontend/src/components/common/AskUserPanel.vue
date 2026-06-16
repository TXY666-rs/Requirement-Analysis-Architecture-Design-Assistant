<template>
  <div class="ask-panel">
    <!-- Header with progress -->
    <div class="ask-panel-header">
      <el-icon :size="14"><ChatDotRound /></el-icon>
      <span>需要确认几个问题</span>
      <div class="ask-progress" v-if="total > 0">
        <span
          v-for="i in total" :key="i"
          class="ask-dot"
          :class="{ done: isAnswered(i - 1), current: i - 1 === currentStep && !isAnswered(i - 1) }"
        ></span>
      </div>
    </div>

    <!-- Answered summary (previous questions) -->
    <div class="ask-answered-list" v-if="currentStep > 0">
      <div
        v-for="qi in currentStep"
        :key="qi"
        class="ask-answered-item"
        @click="goToStep(qi - 1)"
      >
        <span class="ask-answered-num">{{ parsedQuestions[qi - 1]?.number }}</span>
        <span class="ask-answered-text">{{ parsedQuestions[qi - 1]?.text }}</span>
        <span class="ask-answered-val">{{ getDisplayAnswer(qi - 1) }}</span>
        <el-icon :size="12" class="ask-answered-edit"><Edit /></el-icon>
      </div>
    </div>

    <!-- Current question -->
    <div class="ask-current" v-if="currentQuestion && !allAnswered">
      <div class="ask-q-label">
        <span class="ask-q-num">{{ currentQuestion.number }}</span>
        <span class="ask-q-text">{{ currentQuestion.text }}</span>
      </div>

      <!-- Option cards -->
      <div class="ask-options" v-if="currentQuestion.options.length">
        <button
          v-for="opt in currentQuestion.options"
          :key="opt.label"
          class="ask-opt"
          :class="{ selected: answers[currentStep] === opt.label }"
          :disabled="disabled"
          @click="selectOption(opt.label)"
        >
          <span class="ask-opt-key">{{ opt.label }}</span>
          <span class="ask-opt-val">{{ opt.text }}</span>
        </button>
      </div>

      <!-- Custom option (always last) -->
      <div class="ask-custom-row">
        <button
          class="ask-opt ask-opt-custom"
          :class="{ selected: isCustomSelected }"
          :disabled="disabled"
          @click="activateCustom"
        >
          <span class="ask-opt-key">...</span>
          <span class="ask-opt-val">自定义</span>
        </button>
      </div>

      <!-- Custom text input -->
      <div class="ask-custom-input" v-if="isCustomActive">
        <input
          ref="customInputRef"
          v-model="customTexts[currentStep]"
          class="ask-text-field"
          :disabled="disabled"
          placeholder="输入你的答案，按 Enter 确认"
          @keydown.enter.stop="confirmCustom"
        />
      </div>

      <!-- No options fallback -->
      <div class="ask-custom-input" v-if="!currentQuestion.options.length">
        <input
          v-model="customTexts[currentStep]"
          class="ask-text-field"
          placeholder="请输入你的回答，按 Enter 确认"
          @keydown.enter.stop="confirmCustom"
        />
      </div>
    </div>

    <!-- All done -->
    <div class="ask-done" v-if="allAnswered">
      <div class="ask-done-msg">所有问题已回答</div>
      <button class="ask-submit-btn" :disabled="disabled" @click="submitAll">
        {{ disabled ? '提交中...' : '提交回答' }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { ChatDotRound, Edit } from '@element-plus/icons-vue'

interface ParsedOption { label: string; text: string }
interface ParsedQuestion { number: number; text: string; options: ParsedOption[] }

const props = defineProps<{ questionText: string; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'submit', answer: string): void }>()

const currentStep = ref(0)
const answers = ref<Record<number, string>>({})       // option label answers
const customTexts = ref<Record<number, string>>({})    // custom text answers
const customInputRef = ref<HTMLInputElement | null>(null)

const parsedQuestions = computed<ParsedQuestion[]>(() => {
  const text = props.questionText.trim()
  if (!text) return []

  const numberPattern = /(?:^|\n)\s*(\d+)\s*[.、．．)\uff09]\s*/
  const parts = text.split(numberPattern).filter(Boolean)
  const questions: ParsedQuestion[] = []
  let i = 0

  if (parts.length > 0 && !/^\d+$/.test(parts[0])) i = 1

  while (i + 1 < parts.length) {
    const num = parseInt(parts[i])
    const content = (parts[i + 1] || '').trim()
    i += 2

    const options: ParsedOption[] = []
    const optPattern = /([A-Z])\s*[.、．．)\uff09:：]\s*([^\n]*)/g
    let m
    while ((m = optPattern.exec(content)) !== null) {
      options.push({ label: m[1], text: m[2].trim() })
    }

    let qText = content
    if (options.length) {
      const firstOptIdx = content.search(/[A-Z]\s*[.、．．)\uff09:：]/)
      qText = firstOptIdx > 0 ? content.substring(0, firstOptIdx).trim() : content.split('\n')[0]?.trim() || content
    }
    qText = qText.replace(/[：:？?]\s*$/, '').trim()
    questions.push({ number: num, text: qText, options })
  }

  if (!questions.length && text) {
    // 整段没有 A/B/C 格式选项时，检测是否是"确认类"问题，
    // 自动给一个 A. 确认 / B. 调整 / C. 补充说明 的默认选项面板
    const cleaned = text.replace(/[：:？?]\s*$/, '').trim()
    const confirmPattern = /确认|是否OK|是否ok|是否同意|是否可以|接受吗|可以吗|需要修改|可以开始|开始执行|确认无误|ok 吗|OK 吗/i
    if (confirmPattern.test(cleaned)) {
      questions.push({
        number: 1,
        text: cleaned,
        options: [
          { label: 'A', text: '确认，继续' },
          { label: 'B', text: '需要调整（说明）' },
        ],
      })
    } else {
      questions.push({ number: 1, text: cleaned, options: [] })
    }
  }

  return questions
})

const total = computed(() => parsedQuestions.value.length)
const currentQuestion = computed(() => parsedQuestions.value[currentStep.value] || null)
const allAnswered = computed(() => parsedQuestions.value.every((_, qi) => getAnswer(qi)))

const isCustomSelected = computed(() => {
  return !answers.value[currentStep.value] && !!customTexts.value[currentStep.value]?.trim()
})

const isCustomActive = computed(() => {
  return isCustomSelected.value || (!answers.value[currentStep.value] && !currentQuestion.value?.options.length)
})

function isAnswered(qi: number): boolean {
  return !!getAnswer(qi)
}

function getAnswer(qi: number): string {
  if (answers.value[qi]) return answers.value[qi]
  return customTexts.value[qi]?.trim() || ''
}

function getDisplayAnswer(qi: number): string {
  const a = getAnswer(qi)
  if (!a) return ''
  const q = parsedQuestions.value[qi]
  if (q?.options.length && a.length === 1) {
    const opt = q.options.find(o => o.label === a)
    return opt ? `${a}. ${opt.text}` : a
  }
  return a
}

function selectOption(label: string) {
  answers.value[currentStep.value] = label
  customTexts.value[currentStep.value] = ''
  advance()
}

function activateCustom() {
  delete answers.value[currentStep.value]
  nextTick(() => customInputRef.value?.focus())
}

function confirmCustom() {
  const text = customTexts.value[currentStep.value]?.trim()
  if (text) advance()
}

function advance() {
  if (currentStep.value < total.value - 1) {
    currentStep.value++
  }
}

function goToStep(step: number) {
  if (step >= 0 && step < total.value) {
    currentStep.value = step
  }
}

function submitAll() {
  if (props.disabled) return
  const parts = parsedQuestions.value.map((q, qi) => {
    const a = getAnswer(qi) || '跳过'
    return `${q.number},${a}`
  })
  emit('submit', parts.join(','))
}
</script>

<style scoped>
.ask-panel {
  background: rgba(139, 92, 246, 0.04);
  border: 1px solid rgba(139, 92, 246, 0.15);
  border-radius: 12px;
  padding: 14px 16px;
}

.ask-panel-header {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #a78bfa;
  font-size: 13px;
  font-weight: 500;
  margin-bottom: 10px;
}

.ask-progress {
  margin-left: auto;
  display: flex;
  gap: 4px;
}
.ask-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: rgba(255,255,255,0.1);
  transition: all 0.2s;
}
.ask-dot.done {
  background: #8b5cf6;
}
.ask-dot.current {
  background: rgba(139, 92, 246, 0.4);
  box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.2);
}

/* Answered list */
.ask-answered-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-bottom: 10px;
}
.ask-answered-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 8px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 12px;
  color: rgba(255,255,255,0.45);
  transition: background 0.1s;
}
.ask-answered-item:hover {
  background: rgba(255,255,255,0.04);
}
.ask-answered-num {
  flex-shrink: 0;
  width: 18px;
  height: 18px;
  border-radius: 4px;
  background: rgba(139, 92, 246, 0.1);
  color: #a78bfa;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
}
.ask-answered-text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ask-answered-val {
  flex-shrink: 0;
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba(139, 92, 246, 0.6);
  font-weight: 500;
}
.ask-answered-edit {
  color: rgba(255,255,255,0.2);
  flex-shrink: 0;
}

/* Current question */
.ask-q-label {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.ask-q-num {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  background: rgba(139, 92, 246, 0.15);
  color: #a78bfa;
  border-radius: 7px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 600;
}
.ask-q-text {
  color: rgba(255,255,255,0.9);
  font-size: 14px;
  line-height: 1.5;
  padding-top: 1px;
}

.ask-options {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 6px;
}

.ask-opt {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 10px;
  background: rgba(255,255,255,0.02);
  color: rgba(255,255,255,0.75);
  cursor: pointer;
  font-size: 13px;
  font-family: inherit;
  transition: all 0.15s;
  text-align: left;
  width: 100%;
}
.ask-opt:hover {
  background: rgba(139, 92, 246, 0.06);
  border-color: rgba(139, 92, 246, 0.25);
}
.ask-opt.selected {
  background: rgba(139, 92, 246, 0.12);
  border-color: rgba(139, 92, 246, 0.5);
  color: #c4b5fd;
}

.ask-opt-key {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: rgba(255,255,255,0.06);
  color: rgba(255,255,255,0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
}
.ask-opt.selected .ask-opt-key {
  background: rgba(139, 92, 246, 0.25);
  color: #c4b5fd;
}

.ask-opt-val {
  flex: 1;
  line-height: 1.4;
}

.ask-custom-row {
  margin-bottom: 4px;
}

.ask-custom-input {
  margin-top: 4px;
}
.ask-text-field {
  width: 100%;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(139, 92, 246, 0.3);
  border-radius: 8px;
  color: rgba(255,255,255,0.9);
  font-size: 13px;
  padding: 8px 12px;
  outline: none;
  font-family: inherit;
  box-sizing: border-box;
}
.ask-text-field:focus {
  border-color: rgba(139, 92, 246, 0.6);
}
.ask-text-field::placeholder {
  color: rgba(255,255,255,0.2);
}

/* All done */
.ask-done {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.ask-done-msg {
  color: rgba(255,255,255,0.5);
  font-size: 13px;
}
.ask-submit-btn {
  padding: 8px 24px;
  border-radius: 8px;
  border: none;
  background: linear-gradient(135deg, #8b5cf6, #7c3aed);
  color: white;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.15s;
}
.ask-opt:disabled,
.ask-text-field:disabled,
.ask-submit-btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.ask-submit-btn:hover:not(:disabled) {
  box-shadow: 0 4px 16px rgba(139, 92, 246, 0.3);
}
</style>
