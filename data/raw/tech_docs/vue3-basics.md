# Vue 3 Composition API 基础

## 简介
Vue 3 引入了 Composition API，提供更灵活的代码组织方式，特别适合大型组件和逻辑复用。

## setup 函数
`<script setup>` 是 Composition API 的语法糖，简化了组件定义：

```vue
<script setup>
import { ref, reactive, computed, onMounted } from 'vue'

// 响应式状态
const count = ref(0)
const user = reactive({ name: '张三', age: 25 })

// 计算属性
const doubleCount = computed(() => count.value * 2)

// 方法
function increment() {
  count.value++
}

// 生命周期
onMounted(() => {
  console.log('组件已挂载')
})
</script>
```

## 响应式系统
- `ref()`：创建基本类型的响应式引用
- `reactive()`：创建对象的响应式代理
- `computed()`：创建计算属性
- `watch()`：监听响应式数据变化

## 组件通信
- `defineProps()`：接收父组件传递的 props
- `defineEmits()`：声明组件触发的事件
- `provide/inject`：跨层级依赖注入

## 组合式函数 (Composables)
将可复用的逻辑提取到独立函数中：

```javascript
// useCounter.js
import { ref } from 'vue'

export function useCounter(initialValue = 0) {
  const count = ref(initialValue)
  const increment = () => count.value++
  const decrement = () => count.value--
  return { count, increment, decrement }
}
```
