import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/auth/LoginView.vue'),
      meta: {
        title: '登录',
        requiresAuth: false,
        layout: 'auth'
      }
    },
    {
      path: '/register',
      name: 'Register',
      component: () => import('@/views/auth/RegisterView.vue'),
      meta: {
        title: '注册',
        requiresAuth: false,
        layout: 'auth'
      }
    },
    {
      path: '/review',
      name: 'ClientReview',
      component: () => import('@/views/fission/ClientReviewView.vue'),
      meta: {
        title: '内容审核',
        requiresAuth: false,
        layout: 'blank'
      }
    },
    {
      path: '/',
      component: () => import('@/layouts/MainLayout.vue'),
      meta: {
        requiresAuth: true
      },
      children: [
        {
          path: '',
          redirect: '/materials'
        },
        {
          path: '/materials',
          name: 'Materials',
          component: () => import('@/views/materials/MaterialsView.vue'),
          meta: {
            title: '素材库',
            requiresAuth: true
          }
        },
        {
          path: '/notes',
          name: 'Notes',
          component: () => import('@/views/notes/NotesView.vue'),
          meta: {
            title: '笔记库',
            requiresAuth: true
          }
        },
        {
          path: '/fission/data',
          name: 'FissionData',
          component: () => import('@/views/fission/DataCollectView.vue'),
          meta: {
            title: '数据采集',
            requiresAuth: true
          }
        },
        {
          path: '/fission/process',
          name: 'FissionProcess',
          component: () => import('@/views/fission/MaterialProcessView.vue'),
          meta: {
            title: '素材加工',
            requiresAuth: true
          }
        },
        {
          path: '/fission/generate',
          name: 'FissionGenerate',
          component: () => import('@/views/fission/SmartGenerateView.vue'),
          meta: {
            title: '智能生成',
            requiresAuth: true
          }
        },
        {
          path: '/fission/audit',
          name: 'FissionAudit',
          component: () => import('@/views/fission/AuditUploadView.vue'),
          meta: {
            title: '审核上传',
            requiresAuth: true
          }
        },
        {
          path: '/fission/records',
          name: 'FissionRecords',
          component: () => import('@/views/fission/PublishRecordView.vue'),
          meta: {
            title: '发布记录',
            requiresAuth: true
          }
        },
        {
          path: '/profile',
          name: 'Profile',
          component: () => import('@/views/profile/ProfileView.vue'),
          meta: {
            title: '个人中心',
            requiresAuth: true
          }
        }
      ]
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'NotFound',
      component: () => import('@/views/error/NotFoundView.vue'),
      meta: {
        title: '页面未找到'
      }
    }
  ]
})

// 路由守卫
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()

  // 设置页面标题
  if (to.meta.title) {
    document.title = `${to.meta.title} - AI内容生成平台`
  }

  // 检查是否需要认证
  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    next('/login')
    return
  }

  // 如果已登录用户访问登录/注册页面，重定向到首页
  if (authStore.isAuthenticated && (to.name === 'Login' || to.name === 'Register')) {
    next('/materials')
    return
  }

  next()
})

export default router
