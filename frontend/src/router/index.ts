import { createRouter, createWebHistory } from 'vue-router'

import ChatView from '@/views/ChatView.vue'
import DataView from '@/views/DataView.vue'
import KnowledgeView from '@/views/KnowledgeView.vue'
import LiteratureView from '@/views/LiteratureView.vue'
import ModulePlaceholder from '@/views/ModulePlaceholder.vue'
import PptView from '@/views/PptView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: ChatView, meta: { nav: 'home', title: '首页' } },
    { path: '/chat', name: 'chat', component: ChatView, meta: { nav: 'chat', title: '会话' } },
    {
      path: '/workbench',
      name: 'workbench',
      component: WorkbenchView,
      meta: { nav: 'workbench', title: '工作台' },
    },
    {
      path: '/knowledge',
      name: 'knowledge',
      component: KnowledgeView,
      meta: { nav: 'knowledge', title: '知识库', desc: '论文、代码与技术文档的知识检索。', icon: 'book' },
    },
    {
      path: '/data',
      name: 'data',
      component: DataView,
      meta: { nav: 'data', title: '数据分析' },
    },
    {
      path: '/literature',
      name: 'literature',
      component: LiteratureView,
      meta: { nav: 'literature', title: '文献与开题' },
    },
    {
      path: '/ppt',
      name: 'ppt',
      component: PptView,
      meta: { title: '论文转PPT' },
    },
    {
      path: '/repro',
      name: 'repro',
      component: ModulePlaceholder,
      meta: { nav: '', title: '代码复现与调试', desc: '环境感知、依赖解析、复现指南与错误诊断。', icon: 'code' },
    },
    {
      path: '/experiments',
      name: 'experiments',
      component: ModulePlaceholder,
      meta: { nav: 'experiments', title: '实验记录', desc: '实验指标、误差分析与科研报告生成。', icon: 'flask' },
    },
    {
      path: '/experiences',
      name: 'experiences',
      component: ModulePlaceholder,
      meta: { nav: 'experiences', title: '经验中心', desc: '执行轨迹、可复用科研经验与持续优化。', icon: 'star' },
    },
    {
      path: '/settings',
      name: 'settings',
      component: ModulePlaceholder,
      meta: { nav: 'settings', title: '设置', desc: '模型、数据源与系统参数配置。', icon: 'settings' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

export default router
