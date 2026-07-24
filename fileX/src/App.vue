<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useFileStore, useNavStore, useSystemStore } from './stores'
import NavBar from './components/navbar/NavBar.vue'
import SideBar from './components/sidebar/SideBar.vue'
import FileList from './components/filelist/FileList.vue'
import DesktopView from './components/desktop/DesktopView.vue'
import ContextMenu from './components/contextmenu/ContextMenu.vue'

const fileStore = useFileStore()
const navStore = useNavStore()
const systemStore = useSystemStore()

const showDesktop = ref(true)
const contextMenu = ref({ visible: false, x: 0, y: 0, target: null as any, isBackground: true })

onMounted(async () => {
  await systemStore.loadDrives()
  // Navigate to a default path
  const homePath = 'C:\\'
  fileStore.navigateTo(homePath)
  navStore.push(homePath)
})

function handleNavigate(path: string) {
  showDesktop.value = false
  fileStore.navigateTo(path)
  navStore.push(path)
}

function handleBack() {
  const path = navStore.goBack()
  if (path) fileStore.navigateTo(path)
}

function handleForward() {
  const path = navStore.goForward()
  if (path) fileStore.navigateTo(path)
}

function handleUp() {
  if (fileStore.parentPath) {
    handleNavigate(fileStore.parentPath)
  }
}

function handleShowDesktop() {
  showDesktop.value = true
}

function handleContextMenu(e: MouseEvent, target: any = null) {
  e.preventDefault()
  contextMenu.value = {
    visible: true,
    x: e.clientX,
    y: e.clientY,
    target,
    isBackground: !target,
  }
}

function handleCloseContextMenu() {
  contextMenu.value.visible = false
}
</script>

<template>
  <div class="app-container" @click="handleCloseContextMenu">
    <NavBar
      :path="fileStore.currentPath"
      :path-parts="fileStore.pathParts"
      :filter-text="fileStore.filterText"
      @navigate="handleNavigate"
      @back="handleBack"
      @forward="handleForward"
      @up="handleUp"
      @desktop="handleShowDesktop"
      @filter="fileStore.setFilter"
      @command="(cmd) => {}"
    />
    
    <div class="main-content">
      <SideBar
        :drives="systemStore.drives"
        @navigate="handleNavigate"
      />
      
      <div class="content-area" @contextmenu="handleContextMenu($event, null)">
        <DesktopView
          v-if="showDesktop"
          @navigate="handleNavigate"
          @contextmenu="handleContextMenu"
        />
        <FileList
          v-else
          :items="fileStore.items"
          :selected-paths="fileStore.selectedPaths"
          :view-mode="fileStore.viewMode"
          :sort-option="fileStore.sortOption"
          :folders-first="fileStore.foldersFirst"
          :loading="fileStore.loading"
          @select="fileStore.toggleSelect"
          @select-all="fileStore.selectAll"
          @open="(item) => item.isDir ? handleNavigate(item.path) : {}"
          @sort="fileStore.setSort"
          @toggle-folders-first="fileStore.setFoldersFirst"
          @contextmenu="handleContextMenu"
        />
      </div>
    </div>
    
    <ContextMenu
      v-if="contextMenu.visible"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :target="contextMenu.target"
      :is-background="contextMenu.isBackground"
      @close="handleCloseContextMenu"
      @action="(action, target) => {}"
    />
  </div>
</template>

<style scoped>
.app-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #1e1e1e;
  color: #cccccc;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
  overflow: hidden;
}

.main-content {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.content-area {
  flex: 1;
  overflow: auto;
  background: #252526;
}
</style>
