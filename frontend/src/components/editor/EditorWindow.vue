<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fileApi } from '../../api'

/**
 * 编辑器窗口的内容。
 *
 * 外壳（标题栏、拖动、缩放、最小化、关闭）由 stellarwindowmanager 的 Window 提供；
 * 数据这一头也由窗口自己管：外面只递一个 path 进来（新建时递落点目录），
 * 读内容、记住 encoding、写回都在这里做完，窗口只回传“最后存到了哪”。
 */

/** 打开窗口时传进来的参数：编辑给 path，新建给 directory */
interface EditorArgs {
  /** 要编辑的文件；不给就是新建 */
  path?: string
  /** 新建时落盘的目录 */
  directory?: string
}

/** 窗口关闭时回传给打开方的结果，App.vue 里有一份同名的消费端声明 */
interface EditorResult {
  /** 保存成功后的真实路径 */
  path: string
}

/** 外壳注入给内容组件的管理器，这里只用到三个方法 */
interface WindowHandle {
  getArgs(): EditorArgs
  setResult(result: EditorResult): void
  exit(): void
}

const NEW_FILE_NAME = 'New File.txt'

const props = defineProps<{ manager: WindowHandle }>()

const args = props.manager.getArgs() ?? {}
const content = ref('')
/** readFile 报回来的路径和 encoding，写回时原样用 */
const targetPath = ref(args.path ?? '')
const encoding = ref('utf-8')

const loading = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)
const input = ref<HTMLTextAreaElement | null>(null)

/** 拿不到正文就没得编：二进制、超后端 1MB 限制、路径失效都落在这里 */
async function load(path: string) {
  loading.value = true
  error.value = null
  try {
    const file = await fileApi.readFile(path)
    if (file.binary) {
      error.value = `${baseName(file.path)} 是二进制文件，不能用文本编辑`
      return
    }
    targetPath.value = file.path
    encoding.value = file.encoding
    content.value = file.content
  } catch (e) {
    error.value = `读取失败：${(e as Error).message}`
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  input.value?.focus()
  if (args.path) void load(args.path)
})

/** 写盘成功才 setResult，失败就留在窗口里让用户接着改。 */
async function save() {
  if (loading.value || saving.value || error.value) return
  saving.value = true
  error.value = null
  try {
    const saved = targetPath.value
      ? await fileApi.writeFile(targetPath.value, content.value, encoding.value)
      : await fileApi.mkfile(args.directory || '', NEW_FILE_NAME, content.value)
    props.manager.setResult({ path: saved.path })
    props.manager.exit()
  } catch (e) {
    error.value = `保存失败：${(e as Error).message}`
  } finally {
    saving.value = false
  }
}

function cancel() {
  props.manager.exit()
}

/** Ctrl+S 保存、Esc 取消。绑在文本框上，多开几个窗口时不会互相抢快捷键。 */
function handleKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    void save()
  } else if (e.key === 'Escape') {
    e.preventDefault()
    cancel()
  }
}

/** 完整路径太长，提示里只留文件名。 */
function baseName(path: string): string {
  return path.split(/[\\/]/).pop() || path
}
</script>

<template>
  <div class="editor-body">
    <div v-if="error" class="editor-error">{{ error }}</div>
    <textarea
      ref="input"
      v-model="content"
      class="editor-textarea"
      :placeholder="loading ? 'Reading…' : 'Enter file content...'"
      :disabled="loading || !!error"
      spellcheck="false"
      @keydown="handleKeydown"
    ></textarea>
    <div class="editor-footer">
      <span class="editor-hint">Ctrl+S 保存 · Esc 取消</span>
      <button class="editor-btn cancel" @click="cancel">Cancel</button>
      <button
        class="editor-btn save"
        :disabled="loading || saving || !!error"
        @click="save"
      >{{ saving ? 'Saving…' : 'Save' }}</button>
    </div>
  </div>
</template>

<style scoped>
.editor-body {
  display: flex;
  flex-direction: column;
  height: 100%;
  /* 外壳整棵子树是 user-select: none，文本框要单独放开 */
  user-select: text;
}

.editor-textarea {
  flex: 1;
  width: 100%;
  min-height: 120px;
  background: #fff;
  border: 1px solid #d0d0d0;
  border-radius: 3px;
  color: #1e1e1e;
  font-family: 'Consolas', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.5;
  padding: 8px;
  resize: none;
  outline: none;
}
.editor-textarea:focus {
  border-color: #0078d4;
}
.editor-textarea:disabled {
  background: #f5f5f5;
  color: #999;
}

.editor-error {
  margin-bottom: 8px;
  padding: 6px 8px;
  border: 1px solid #f1c0c0;
  border-radius: 3px;
  background: #fdf2f2;
  color: #b03030;
  font-size: 12px;
  line-height: 1.4;
}

.editor-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
}

.editor-hint {
  margin-right: auto;
  font-size: 12px;
  font-weight: 400;
  color: #888;
}

.editor-btn {
  padding: 5px 14px;
  border: none;
  border-radius: 3px;
  font-size: 13px;
  cursor: pointer;
}
.editor-btn.cancel {
  background: #e6e6e6;
  color: #333;
}
.editor-btn.cancel:hover {
  background: #d8d8d8;
}
.editor-btn.save {
  background: #0078d4;
  color: #fff;
}
.editor-btn.save:hover {
  background: #106ebe;
}
.editor-btn:disabled {
  opacity: 0.5;
  cursor: default;
}
</style>
