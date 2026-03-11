<template>
  <div class="h-full bg-gray-50 flex flex-col p-4">
    <!-- 头部卡片 -->
    <el-card class="mb-4 shadow-sm border-0" :body-style="{ padding: '16px 20px' }">
      <div class="flex justify-between items-center">
        <div>
          <h2 class="text-xl font-bold text-gray-800 flex items-center gap-2">
            <el-icon class="text-blue-500"><List /></el-icon>
            发布记录
          </h2>
          <p class="text-sm text-gray-500 mt-1 pl-7">查看已上传素材的发布状态及详情</p>
        </div>
        <div class="flex gap-3">
          <el-button 
            type="primary" 
            :disabled="selectedRows.length === 0"
            @click="handleBatchPublish"
            size="large"
            class="shadow-sm hover:shadow transition-all"
          >
            <el-icon class="mr-2"><Upload /></el-icon>
            批量发布
          </el-button>
          <el-button @click="loadData" :loading="loading" icon="Refresh" circle size="large" />
        </div>
      </div>
    </el-card>

    <!-- 列表卡片 -->
    <el-card class="flex-1 border-0 shadow-sm flex flex-col overflow-hidden" :body-style="{ padding: '0', height: '100%', display: 'flex', flexDirection: 'column' }">
      <div class="flex-1 overflow-auto">
        <el-table 
          :data="tableData" 
          v-loading="loading" 
          style="width: 100%" 
          :header-cell-style="{ background: '#f8fafc', color: '#475569', fontWeight: '600' }"
          @selection-change="handleSelectionChange"
          height="100%"
        >
          <el-table-column type="selection" width="50" align="center" />
          <el-table-column label="序号" width="70" align="center">
            <template #default="{ $index }">
              {{ (currentPage - 1) * pageSize + $index + 1 }}
            </template>
          </el-table-column>
          
          <el-table-column label="关联笔记" min-width="280">
            <template #default="{ row }">
              <div class="flex gap-4 items-start py-2">
                <div class="w-20 h-20 flex-shrink-0 bg-gray-100 rounded-lg overflow-hidden border border-gray-200 shadow-sm group">
                   <el-image 
                    v-if="getFirstImage(row.images)"
                    :src="getFirstImage(row.images)" 
                    class="w-full h-full transition-transform duration-300 group-hover:scale-110" 
                    fit="cover"
                    :preview-src-list="getAllImages(row.images)"
                    preview-teleported
                  />
                  <div v-else class="w-full h-full flex items-center justify-center text-gray-300">
                    <el-icon size="24"><Picture /></el-icon>
                  </div>
                </div>
                <div class="min-w-0 flex-1 flex flex-col h-20">
                  <div class="font-bold text-gray-800 line-clamp-1 leading-tight mb-1" :title="row.title">{{ row.title || '无标题' }}</div>
                  <el-tooltip
                    effect="dark"
                    :content="row.content"
                    placement="top-start"
                    :show-after="300"
                    :disabled="!row.content"
                    popper-class="max-w-[400px]"
                  >
                    <div class="text-xs text-gray-500 leading-relaxed tracking-wide opacity-80 overflow-hidden" style="display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical;">
                      {{ row.content || '暂无正文内容' }}
                    </div>
                  </el-tooltip>
                </div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="正式笔记ID" width="200">
             <template #default="{ row }">
               <div v-if="row.publish_note_id" class="flex items-center gap-2">
                 <span class="font-mono text-blue-600 font-bold bg-blue-50 px-2 py-1 rounded">{{ row.publish_note_id }}</span>
                 <el-icon class="text-blue-400 cursor-pointer hover:text-blue-600" @click="copyToClipboard(row.publish_note_id)"><CopyDocument /></el-icon>
               </div>
               <div v-else class="text-xs text-gray-400 italic pl-1">暂未关联</div>
             </template>
          </el-table-column>

          <el-table-column label="上传信息" min-width="220">
            <template #default="{ row }">
              <div class="space-y-2 py-1">
                <template v-if="row.temporary_id || row.advertiser_id">
                  <div v-if="row.temporary_id" class="flex items-center text-xs">
                    <span class="text-gray-500 w-16 flex-shrink-0">临时 ID:</span>
                    <span class="font-mono text-gray-700 bg-gray-50 px-1.5 py-0.5 rounded border border-gray-100 truncate" :title="row.temporary_id">{{ row.temporary_id }}</span>
                  </div>
                  <div v-if="row.advertiser_id" class="flex items-center text-xs">
                    <span class="text-gray-500 w-16 flex-shrink-0">广告主:</span>
                    <span class="font-mono text-gray-700 bg-gray-50 px-1.5 py-0.5 rounded border border-gray-100 truncate">{{ row.advertiser_id }}</span>
                  </div>
                </template>
                <div v-else class="text-xs text-gray-400 italic pl-1">暂无信息</div>
              </div>
            </template>
          </el-table-column>

          <el-table-column prop="created_at" label="上传时间" width="170">
            <template #default="{ row }">
              <span class="text-sm text-gray-600 font-mono">{{ formatTime(row.created_at) }}</span>
            </template>
          </el-table-column>

          <el-table-column label="状态" width="100" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.status === 1" type="success" effect="light" round>发布成功</el-tag>
              <el-tag v-else-if="row.status === 2" type="danger" effect="light" round>发布失败</el-tag>
              <el-tag v-else-if="row.publish_note_id" type="success" effect="light" round>已发布</el-tag>
              <el-tag v-else type="info" effect="plain" round>待发布</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 分页 -->
      <div class="p-4 border-t border-gray-100 flex justify-end bg-white">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @size-change="handleSizeChange"
          @current-change="handleCurrentChange"
        />
      </div>
    </el-card>

    <!-- 批量发布弹窗 -->
    <el-dialog
      v-model="batchDialogVisible"
      title="批量发布素材"
      width="500px"
      align-center
      class="rounded-lg overflow-hidden"
      :close-on-click-modal="!isBatchPublishing"
      :show-close="!isBatchPublishing"
    >
      <div class="px-2 py-4">
        <div class="mb-6">
          <div class="flex items-center gap-2 mb-3 text-gray-700">
             <el-icon class="text-blue-500"><User /></el-icon>
             <span class="font-medium">广告主配置</span>
          </div>
          <el-input 
            v-model="batchAdvertiserId" 
            placeholder="请输入广告主 ID" 
            size="large"
            :prefix-icon="User"
          >
             <template #append>
               <span class="text-gray-500 text-xs">将发布 {{ selectedRows.length }} 条素材</span>
             </template>
          </el-input>
        </div>
        
        <div v-if="isBatchPublishing" class="bg-gray-50 rounded-lg p-4 border border-gray-100">
          <div class="flex justify-between items-center mb-3">
            <span class="text-sm font-bold text-gray-700">正在发布...</span>
            <span class="text-xs font-mono bg-white px-2 py-0.5 rounded border border-gray-200 text-blue-600">
              {{ batchProgress }} / {{ batchTotal }}
            </span>
          </div>
          <el-progress 
            :percentage="batchTotal > 0 ? Math.floor((batchProgress / batchTotal) * 100) : 0" 
            :stroke-width="12"
            striped
            striped-flow
            :status="batchProgress === batchTotal ? 'success' : ''"
          />
          <div class="flex gap-4 mt-3 text-xs">
             <div class="flex items-center gap-1 text-green-600">
               <el-icon><CircleCheckFilled /></el-icon> 成功: {{ batchSuccessCount }}
             </div>
             <div class="flex items-center gap-1 text-red-500">
               <el-icon><CircleCloseFilled /></el-icon> 失败: {{ batchFailCount }}
             </div>
          </div>
        </div>
      </div>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="batchDialogVisible = false" :disabled="isBatchPublishing" size="large">取消</el-button>
          <el-button type="primary" @click="confirmBatchPublish" :loading="isBatchPublishing" size="large">
            {{ isBatchPublishing ? '发布中...' : '开始发布' }}
          </el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Picture, Refresh, Upload, List, CopyDocument, User, CircleCheckFilled, CircleCloseFilled, Document } from '@element-plus/icons-vue'
import { listPublishRecords, type PublishRecordItem, updatePublishRecord } from '@/api/publish'
import { saveAdMaterialNote } from '@/api/generate'
import { ElMessage, ElMessageBox } from 'element-plus'
import dayjs from 'dayjs'

const loading = ref(false)
const tableData = ref<PublishRecordItem[]>([])
const total = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)

// 批量发布相关
const selectedRows = ref<PublishRecordItem[]>([])
const batchDialogVisible = ref(false)
const batchAdvertiserId = ref('')
const isBatchPublishing = ref(false)
const batchProgress = ref(0)
const batchTotal = ref(0)
const batchSuccessCount = ref(0)
const batchFailCount = ref(0)

const handleSelectionChange = (val: PublishRecordItem[]) => {
  selectedRows.value = val
}

const handleBatchPublish = () => {
  if (selectedRows.value.length === 0) {
    ElMessage.warning('请先选择要发布的记录')
    return
  }
  
  // 如果选中的记录中已经有广告主ID，可以尝试取第一个作为默认值
  const firstId = selectedRows.value.find(r => r.advertiser_id)?.advertiser_id
  if (firstId) {
    batchAdvertiserId.value = firstId
  }
  
  // 重置计数器
  batchProgress.value = 0
  batchSuccessCount.value = 0
  batchFailCount.value = 0
  
  batchDialogVisible.value = true
}

const confirmBatchPublish = async () => {
  if (!batchAdvertiserId.value) {
    ElMessage.warning('请输入广告主 ID')
    return
  }
  
  isBatchPublishing.value = true
  batchProgress.value = 0
  batchSuccessCount.value = 0
  batchFailCount.value = 0
  batchTotal.value = selectedRows.value.length
  
  for (const item of selectedRows.value) {
    try {
      // 解析图片
      let images: string[] = []
      try {
        images = JSON.parse(item.images || '[]')
      } catch {
        images = []
      }
      
      const resp = await saveAdMaterialNote(
        batchAdvertiserId.value,
        images,
        item.title || '',
        item.content || ''
      )

      // 上传成功后更新记录
      if (resp.success && resp.data?.temporaryInfo.temporaryId) {
        await updatePublishRecord({
          fission_id: item.fission_id,
          temporary_id: resp.data.temporaryInfo.temporaryId,
          advertiser_id: batchAdvertiserId.value, 
          status: 1
        })
        batchSuccessCount.value++
      } else {
        console.warn(`发布失败 [ID: ${item.id}]:`, resp)
        // 记录失败状态
        await updatePublishRecord({
          fission_id: item.fission_id,
          status: 2 // 发布失败
        })
        batchFailCount.value++
      }
    } catch (e) {
      console.error(`Failed to publish record ${item.id}`, e)
      // 记录失败状态
      try {
        await updatePublishRecord({
          fission_id: item.fission_id,
          status: 2 // 发布失败
        })
      } catch (err) {
        console.error('Failed to update failure status', err)
      }
      batchFailCount.value++
    } finally {
      batchProgress.value++
    }
  }
  
  isBatchPublishing.value = false
  batchDialogVisible.value = false
  
  if (batchFailCount.value === 0) {
    ElMessage.success(`成功发布 ${batchSuccessCount.value} 条素材`)
  } else {
    ElMessage.warning(`发布完成：成功 ${batchSuccessCount.value} 条，失败 ${batchFailCount.value} 条`)
  }
  
  loadData()
}

const loadData = async () => {
  loading.value = true
  try {
    const res = await listPublishRecords(currentPage.value, pageSize.value)
    tableData.value = res.data.items
    total.value = res.data.total
  } catch (error) {
    console.error('Failed to load records', error)
  } finally {
    loading.value = false
  }
}

const handleSizeChange = (val: number) => {
  pageSize.value = val
  loadData()
}

const handleCurrentChange = (val: number) => {
  currentPage.value = val
  loadData()
}

const formatTime = (time: string) => {
  return dayjs(time).format('YYYY-MM-DD HH:mm:ss')
}

const getFirstImage = (jsonStr?: string) => {
  try {
    const arr = JSON.parse(jsonStr || '[]')
    return arr[0] || ''
  } catch {
    return ''
  }
}

const getAllImages = (jsonStr?: string) => {
  try {
    return JSON.parse(jsonStr || '[]')
  } catch {
    return []
  }
}

const copyToClipboard = async (text: string) => {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('复制成功')
  } catch (err) {
    ElMessage.error('复制失败')
  }
}

onMounted(() => {
  loadData()
})
</script>

<style scoped>
:deep(.el-table__header) {
  font-weight: 600;
}
</style>
