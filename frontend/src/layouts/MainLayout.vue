<template>
  <div class="min-h-screen bg-gray-50">
    <!-- 主容器 -->
    <div class="flex h-screen">
      <!-- 侧边栏 -->
      <aside
        :class="[
          'bg-white shadow-lg transition-all duration-300 z-10',
          isCollapsed ? 'w-16' : 'w-64'
        ]"
      >
        <!-- Logo区域 -->
        <div class="h-16 flex items-center justify-between px-4 border-b border-gray-200">
          <div v-if="!isCollapsed" class="flex items-center space-x-3">
            <div class="w-8 h-8 bg-gradient-to-r from-blue-600 to-purple-600 rounded-lg flex items-center justify-center">
              <el-icon class="text-white text-sm"><Magic /></el-icon>
            </div>
            <span class="text-lg font-bold text-gray-800">AI内容平台</span>
          </div>
          <div v-else class="flex items-center justify-center w-full">
            <div class="w-8 h-8 bg-gradient-to-r from-blue-600 to-purple-600 rounded-lg flex items-center justify-center">
              <el-icon class="text-white text-sm"><Magic /></el-icon>
            </div>
          </div>
          <el-button
            :icon="isCollapsed ? Expand : Fold"
            text
            @click="toggleSidebar"
            class="text-gray-500 hover:text-gray-700"
          />
        </div>

        <!-- 导航菜单 -->
        <nav class="p-4">
          <el-menu
            :default-active="$route.path"
            :collapse="isCollapsed"
            class="border-none"
            router
          >
            <!-- AI笔记生成模块 -->
            <!-- <el-sub-menu index="ai-content">
              <template #title>
                <el-icon><Document /></el-icon>
                <span>AI笔记生成</span>
              </template>

              <el-menu-item index="/materials">
                <el-icon><Picture /></el-icon>
                <span>素材库</span>
              </el-menu-item>

              <el-menu-item index="/notes">
                <el-icon><Edit /></el-icon>
                <span>笔记库</span>
              </el-menu-item>
            </el-sub-menu> -->

            <el-sub-menu index="fission">
              <template #title>
                <el-icon><Document /></el-icon>
                <span>笔记裂变</span>
              </template>

              <el-menu-item index="/fission/data">
                <el-icon><Document /></el-icon>
                <span>数据采集</span>
              </el-menu-item>

              <el-menu-item index="/fission/process">
                <el-icon><Edit /></el-icon>
                <span>素材加工</span>
              </el-menu-item>

              <el-menu-item index="/fission/generate">
                <el-icon><MagicStick /></el-icon>
                <span>智能生成</span>
              </el-menu-item>

              <el-menu-item index="/fission/audit">
                <el-icon><Upload /></el-icon>
                <span>审核上传</span>
              </el-menu-item>

              <el-menu-item index="/fission/records">
                <el-icon><List /></el-icon>
                <span>发布记录</span>
              </el-menu-item>
            </el-sub-menu>
          </el-menu>
        </nav>
      </aside>

      <!-- 主内容区域 -->
      <div class="flex-1 flex flex-col min-w-0">
        <!-- 顶部导航栏 -->
        <header class="h-16 bg-white shadow-sm border-b border-gray-200 flex items-center justify-between px-6">
          <div class="flex items-center space-x-4">
            <el-breadcrumb separator="/">
              <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
              <el-breadcrumb-item v-if="$route.meta.title">
                {{ $route.meta.title }}
              </el-breadcrumb-item>
            </el-breadcrumb>
          </div>

          <!-- 右侧用户区域 -->
          <div class="flex items-center space-x-4">
            <!-- 通知图标 -->
            <el-button :icon="Bell" text class="text-gray-600 hover:text-gray-800" />

            <!-- 用户头像下拉菜单 -->
            <el-dropdown @command="handleUserCommand">
              <div class="flex items-center space-x-3 cursor-pointer hover:bg-gray-100 rounded-lg px-3 py-2 -mx-3 transition-colors">
                <el-avatar
                  :size="36"
                  :src="authStore.user?.avatar_url"
                  :alt="authStore.user?.nickname || '用户'"
                >
                  <el-icon><User /></el-icon>
                </el-avatar>
                <div v-if="!isCollapsed" class="text-left">
                  <p class="text-sm font-medium text-gray-900">
                    {{ authStore.user?.nickname || `用户${authStore.user?.phone?.slice(-4)}` }}
                  </p>
                  <p class="text-xs text-gray-500">{{ authStore.user?.phone }}</p>
                </div>
                <el-icon class="text-gray-400"><ArrowDown /></el-icon>
              </div>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="profile">
                    <el-icon><User /></el-icon>
                    个人中心
                  </el-dropdown-item>
                  <el-dropdown-item command="settings">
                    <el-icon><Setting /></el-icon>
                    账号设置
                  </el-dropdown-item>
                  <el-dropdown-item divided command="logout" class="text-red-600">
                    <el-icon><SwitchButton /></el-icon>
                    退出登录
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </header>

        <!-- 页面内容 -->
        <main class="flex-1 overflow-auto bg-gray-50">
          <router-view />
        </main>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ElMessageBox } from 'element-plus'
import {
  MagicStick, Document, Picture, Edit, Fold, Expand, Bell, User,
  ArrowDown, Setting, SwitchButton
} from '@element-plus/icons-vue'

const router = useRouter()
const authStore = useAuthStore()

// 侧边栏状态
const isCollapsed = ref(false)

// 切换侧边栏
const toggleSidebar = () => {
  isCollapsed.value = !isCollapsed.value
}

// 处理用户菜单命令
const handleUserCommand = async (command: string) => {
  switch (command) {
    case 'profile':
      router.push('/profile')
      break
    case 'settings':
      // 跳转到设置页面
      break
    case 'logout':
      try {
        await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
          confirmButtonText: '确定',
          cancelButtonText: '取消',
          type: 'warning',
        })
        authStore.logout()
        router.push('/login')
      } catch {
        // 用户取消
      }
      break
  }
}
</script>

<style scoped>
/* 主布局样式 */
.el-menu {
  --el-menu-bg-color: transparent;
  --el-menu-text-color: #6b7280;
  --el-menu-hover-bg-color: #f3f4f6;
  --el-menu-active-color: #3b82f6;
}

.el-menu-item.is-active {
  background-color: #eff6ff;
  color: #3b82f6;
  border-right: 2px solid #3b82f6;
}
/* 主布局样式 */
.el-menu {
  --el-menu-bg-color: transparent;
  --el-menu-text-color: #6b7280;
  --el-menu-hover-bg-color: #f3f4f6;
  --el-menu-active-color: #3b82f6;
}

.el-menu-item.is-active {
  background-color: #eff6ff;
  color: #3b82f6;
  border-right: 2px solid #3b82f6;
}
</style>
