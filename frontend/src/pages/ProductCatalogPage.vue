<template>
  <q-page padding>
    <div class="row q-col-gutter-md items-center">
      <div class="col-12 col-sm">
        <q-input
          v-model="searchQuery"
          label="Search products (name or barcode)"
          outlined
          clearable
          @keyup.enter="fetchProducts"
        >
          <template v-slot:append>
            <q-btn round flat icon="search" @click="fetchProducts" />
          </template>
        </q-input>
      </div>

      <div class="col-12 col-sm-auto">
        <q-btn
          outline
          color="primary"
          icon="cloud_sync"
          label="Atualizar todos"
          class="full-width"
          @click="openBatchDialog"
        />
      </div>

      <div v-if="loading" class="col-12 flex justify-center q-pa-lg">
        <q-spinner color="primary" size="3em" />
      </div>

      <div v-else-if="products.length === 0" class="col-12 text-center q-pa-lg">
        <p class="text-grey-7">No products found.</p>
        <q-btn color="primary" label="Add New Product" to="/add-product" />
      </div>

      <div v-for="product in products" :key="product.id" class="col-12 col-sm-6 col-md-4">
        <q-card class="product-card">
          <q-card-section>
            <div class="row no-wrap items-center q-gutter-x-md">
              <q-img
                v-if="product.image_path"
                :src="product.image_path"
                fit="contain"
                class="product-thumb bg-grey-1 rounded-borders"
              />
              <div
                v-else
                class="product-thumb bg-grey-2 rounded-borders flex flex-center"
              >
                <q-icon name="inventory_2" size="32px" color="grey-5" />
              </div>

              <div class="col min-width-0">
                <div class="text-h6 ellipsis-2-lines">{{ product.name }}</div>
                <div class="text-subtitle2 text-grey-7">Barcode: {{ product.barcode }}</div>
              </div>
            </div>
          </q-card-section>

          <q-separator />

          <q-card-actions align="right">
            <q-btn
              flat
              color="secondary"
              icon="cloud_sync"
              :loading="enrichingId === product.id"
              @click="openEnrichDialog(product)"
            >
              <q-tooltip>Buscar informações nas bases abertas</q-tooltip>
            </q-btn>
            <q-btn flat color="primary" icon="edit" @click="openEditDialog(product)" />
            <q-btn flat color="primary" label="View Prices" @click="showPrices(product)" />
            <q-btn flat color="negative" icon="delete" @click="confirmDelete(product)" />
          </q-card-actions>
        </q-card>
      </div>
    </div>

    <q-page-sticky position="bottom-right" :offset="[18, 18]">
      <q-btn
        fab
        icon="add"
        color="primary"
        to="/add-product"
      >
        <q-tooltip>Add New Product</q-tooltip>
      </q-btn>
    </q-page-sticky>

    <!-- Price / Details Dialog -->
    <q-dialog v-model="priceDialog.show">
      <q-card style="width: 450px; max-width: 90vw;">
        <q-toolbar class="bg-primary text-white">
          <q-toolbar-title>{{ selectedProduct?.name }}</q-toolbar-title>
          <q-btn flat round dense icon="close" v-close-popup />
        </q-toolbar>

        <q-card-section v-if="selectedProduct?.image_path" class="flex justify-center q-pb-none bg-grey-1">
          <q-img
            :src="selectedProduct.image_path"
            fit="contain"
            style="max-height: 160px; width: 100%"
          />
        </q-card-section>

        <q-card-section class="flex justify-center q-pa-md bg-white">
          <div class="text-center">
            <div class="text-caption q-mb-xs">Digital Barcode</div>
            <BarcodeGenerator :value="selectedProduct?.barcode" />
          </div>
        </q-card-section>

        <q-card-section>
          <div class="text-subtitle2 q-mb-sm">Add New Price</div>
          <div class="row q-col-gutter-sm">
            <div class="col-12 col-sm-6">
              <q-select
                v-model="newPrice.market_id"
                :options="markets"
                option-value="id"
                option-label="name"
                emit-value
                map-options
                label="Market"
                outlined
                dense
              />
            </div>

            <div class="col-6 col-sm-6">
              <q-input
                v-model.number="newPrice.value"
                label="Price (R$)"
                type="number"
                step="0.01"
                outlined
                dense
              />
            </div>

            <div class="col-6 col-sm-12">
              <q-input
                v-model="newPrice.date"
                label="Date"
                outlined
                dense
                mask="####-##-##"
                placeholder="Today"
              >
                <template v-slot:append>
                  <q-icon name="event" class="cursor-pointer">
                    <q-popup-proxy ref="dateProxy" cover transition-show="scale" transition-hide="scale">
                      <q-date
                        v-model="newPrice.date"
                        mask="YYYY-MM-DD"
                        @update:model-value="() => $refs.dateProxy.hide()"
                      >
                        <div class="row items-center justify-end">
                          <q-btn v-close-popup label="Close" color="primary" flat />
                        </div>
                      </q-date>
                    </q-popup-proxy>
                  </q-icon>

                  <q-separator vertical inset class="q-mx-sm" />

                  <q-btn
                    flat
                    round
                    color="primary"
                    icon="add"
                    @click="addNewPrice"
                    :loading="newPrice.loading"
                    dense
                  >
                    <q-tooltip>Add Price Entry</q-tooltip>
                  </q-btn>
                </template>
              </q-input>
            </div>
          </div>
        </q-card-section>

        <q-separator />

        <q-card-section style="max-height: 40vh" class="scroll">
          <div class="text-subtitle1 q-mb-sm">Price History</div>
          <q-list bordered separator v-if="priceHistory.length > 0">
            <q-item v-for="price in priceHistory" :key="price.id">
              <q-item-section>
                <q-item-label>{{ price.market?.name || 'Unknown Market' }}</q-item-label>
                <q-item-label
                  caption
                  :class="formatDate(price.updated_at || price.date) === 'Hoje' ? 'text-weight-bold text-positive' : ''"
                >
                  {{ formatDate(price.updated_at || price.date) }}
                </q-item-label>
              </q-item-section>
              <q-item-section side>
                <q-item-label class="text-weight-bold text-primary">
                  R$ {{ price.price.toFixed(2) }}
                </q-item-label>
              </q-item-section>
            </q-item>
          </q-list>
          <div v-else class="text-center q-pa-md text-grey-7">
            No prices registered for this product.
          </div>
        </q-card-section>
      </q-card>
    </q-dialog>

    <!-- Edit Product Dialog (with Manual Photo Support) -->
    <q-dialog v-model="editDialog.show">
      <q-card style="width: 420px; max-width: 92vw">
        <q-card-section>
          <div class="text-h6">Edit Product</div>
        </q-card-section>

        <q-card-section class="q-pt-none q-gutter-y-md">
          <q-input
            v-model="editDialog.name"
            label="Product Name"
            outlined
            dense
            autofocus
            @keyup.enter="saveProductEdit"
          />

          <div class="q-gutter-y-sm">
            <div class="text-caption text-grey-7">Foto do produto</div>

            <div
              v-if="editPhotoPreview"
              class="photo-preview-wrapper bg-grey-1 rounded-borders"
            >
              <q-img
                :src="editPhotoPreview"
                fit="contain"
                style="max-height: 180px; width: 100%"
              />
            </div>

            <div class="row q-col-gutter-xs items-center">
              <div class="col-auto">
                <q-btn
                  outline
                  dense
                  no-caps
                  size="sm"
                  color="primary"
                  icon="photo_camera"
                  label="Tirar foto"
                  @click="triggerEditCameraInput"
                />
              </div>
              <div class="col-auto">
                <q-btn
                  outline
                  dense
                  no-caps
                  size="sm"
                  color="primary"
                  icon="photo_library"
                  label="Galeria"
                  @click="triggerEditGalleryInput"
                />
              </div>
              <div v-if="editPhotoPreview" class="col-auto">
                <q-btn
                  flat
                  dense
                  no-caps
                  size="sm"
                  color="negative"
                  icon="delete"
                  label="Remover foto"
                  @click="removeEditPhoto"
                />
              </div>
            </div>

            <input
              ref="editCameraInputRef"
              type="file"
              accept="image/*"
              capture="environment"
              class="hidden"
              @change="onEditPhotoSelected"
            />
            <input
              ref="editGalleryInputRef"
              type="file"
              accept="image/*"
              class="hidden"
              @change="onEditPhotoSelected"
            />
          </div>
        </q-card-section>

        <q-card-actions align="right" class="text-primary">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn flat label="Save" @click="saveProductEdit" :loading="editDialog.loading" />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Individual Enrichment Confirmation Dialog -->
    <q-dialog v-model="enrichDialog.show">
      <q-card style="width: 480px; max-width: 94vw">
        <q-card-section>
          <div class="text-h6">Confirmar atualização</div>
          <div class="text-caption text-grey-7">
            Fonte: {{ enrichDialog.source || 'Base aberta' }}
          </div>
        </q-card-section>

        <q-card-section class="q-pt-none q-gutter-y-md">
          <div>
            <q-checkbox v-model="enrichDialog.applyName" label="Atualizar nome" />
            <div class="text-caption text-grey-7 q-mb-xs">
              Atual: {{ enrichDialog.product?.name }}
            </div>
            <q-input
              v-model="enrichDialog.suggestedName"
              label="Nome sugerido"
              outlined
              dense
              :disable="!enrichDialog.applyName"
            />
          </div>

          <q-separator />

          <div>
            <q-checkbox
              v-model="enrichDialog.applyImage"
              label="Atualizar foto"
              :disable="!enrichDialog.imageUrl"
            />
            <div class="row q-col-gutter-sm q-mt-xs">
              <div class="col-6 text-center">
                <div class="text-caption text-grey-7 q-mb-xs">Atual</div>
                <div class="compare-photo-box bg-grey-1 rounded-borders flex flex-center">
                  <q-img
                    v-if="enrichDialog.product?.image_path"
                    :src="enrichDialog.product.image_path"
                    fit="contain"
                    style="height: 120px; width: 100%"
                  />
                  <q-icon v-else name="inventory_2" size="36px" color="grey-5" />
                </div>
              </div>
              <div class="col-6 text-center">
                <div class="text-caption text-grey-7 q-mb-xs">Encontrada</div>
                <div class="compare-photo-box bg-grey-1 rounded-borders flex flex-center">
                  <q-img
                    v-if="enrichDialog.imageUrl"
                    :src="enrichDialog.imageUrl"
                    fit="contain"
                    style="height: 120px; width: 100%"
                  />
                  <span v-else class="text-caption text-grey-6">Sem foto</span>
                </div>
              </div>
            </div>
          </div>
        </q-card-section>

        <q-card-actions align="right">
          <q-btn flat label="Cancelar" v-close-popup :disable="enrichDialog.loading" />
          <q-btn
            color="primary"
            unelevated
            label="Aplicar"
            :loading="enrichDialog.loading"
            :disable="!enrichDialog.applyName && !enrichDialog.applyImage"
            @click="confirmEnrichProduct"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>

    <!-- Batch "Atualizar todos" Dialog -->
    <q-dialog v-model="batchDialog.show" :persistent="batchDialog.step === 'running'">
      <q-card style="width: 440px; max-width: 92vw">
        <q-card-section>
          <div class="text-h6">Atualizar todos os produtos</div>
        </q-card-section>

        <q-card-section v-if="batchDialog.step === 'select'" class="q-pt-none">
          <q-option-group
            v-model="batchDialog.mode"
            :options="batchModeOptions"
            color="primary"
          />
        </q-card-section>

        <q-card-section v-else-if="batchDialog.step === 'running'" class="q-pt-none q-gutter-y-sm">
          <div class="text-body2">
            Processando {{ batchDialog.current }} / {{ batchDialog.total }}
          </div>
          <q-linear-progress
            :value="batchDialog.total ? batchDialog.current / batchDialog.total : 0"
            color="primary"
            size="10px"
            rounded
          />
          <div class="text-caption text-grey-7 ellipsis">
            {{ batchDialog.currentName }}
          </div>
          <div class="row q-col-gutter-sm text-caption q-mt-xs">
            <div class="col text-positive">Atualizados: {{ batchDialog.updated }}</div>
            <div class="col text-warning">Não encontrados: {{ batchDialog.notFound }}</div>
            <div class="col text-grey-7">Ignorados: {{ batchDialog.skipped }}</div>
          </div>
        </q-card-section>

        <q-card-section v-else-if="batchDialog.step === 'done'" class="q-pt-none q-gutter-y-xs">
          <div class="text-subtitle2">
            {{ batchDialog.cancelled ? 'Atualização interrompida' : 'Atualização concluída' }}
          </div>
          <div class="text-body2 text-positive">Atualizados: {{ batchDialog.updated }}</div>
          <div class="text-body2 text-warning">Não encontrados: {{ batchDialog.notFound }}</div>
          <div class="text-body2 text-grey-7">Ignorados: {{ batchDialog.skipped }}</div>
        </q-card-section>

        <q-card-actions align="right">
          <template v-if="batchDialog.step === 'select'">
            <q-btn flat label="Cancelar" v-close-popup />
            <q-btn color="primary" unelevated label="Iniciar" @click="startBatchEnrich" />
          </template>
          <template v-else-if="batchDialog.step === 'running'">
            <q-btn flat color="negative" label="Parar" @click="stopBatchEnrich" />
          </template>
          <template v-else>
            <q-btn color="primary" unelevated label="Fechar" @click="closeBatchDialog" />
          </template>
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useQuasar } from 'quasar'
import { api } from 'boot/axios'
import { useAuthStore } from 'src/stores/auth'
import BarcodeGenerator from 'components/BarcodeGenerator.vue'
import { compressImageFile } from 'src/utils/image'

const $q = useQuasar()
const authStore = useAuthStore()

const searchQuery = ref('')
const products = ref([])
const loading = ref(false)
const selectedProduct = ref(null)
const priceHistory = ref([])
const priceDialog = ref({ show: false })
const enrichingId = ref(null)

const markets = ref([])
const newPrice = ref({
  market_id: null,
  value: 0,
  date: null,
  loading: false
})

const editCameraInputRef = ref(null)
const editGalleryInputRef = ref(null)
const editDialog = ref({
  show: false,
  loading: false,
  id: null,
  name: '',
  currentImagePath: '',
  newImageFile: null,
  previewUrl: '',
  removeImage: false
})

const editPhotoPreview = computed(() => {
  if (editDialog.value.previewUrl) return editDialog.value.previewUrl
  if (!editDialog.value.removeImage && editDialog.value.currentImagePath) {
    return editDialog.value.currentImagePath
  }
  return ''
})

const enrichDialog = ref({
  show: false,
  loading: false,
  product: null,
  source: '',
  suggestedName: '',
  imageUrl: '',
  applyName: false,
  applyImage: false
})

const batchModeOptions = [
  { label: 'Apenas completar fotos faltantes (mantém nomes atuais)', value: 'missing_images' },
  { label: 'Atualizar fotos de todos (mantém nomes atuais)', value: 'all_images' },
  { label: 'Atualizar nome e foto de todos encontrados', value: 'all_fields' }
]

const batchDialog = ref({
  show: false,
  step: 'select',
  mode: 'missing_images',
  current: 0,
  total: 0,
  currentName: '',
  updated: 0,
  notFound: 0,
  skipped: 0,
  cancelled: false
})
let batchCancelled = false

function revokeEditPreview() {
  if (editDialog.value.previewUrl) {
    URL.revokeObjectURL(editDialog.value.previewUrl)
    editDialog.value.previewUrl = ''
  }
}

function triggerEditCameraInput() {
  if (editCameraInputRef.value) {
    editCameraInputRef.value.value = ''
    editCameraInputRef.value.click()
  }
}

function triggerEditGalleryInput() {
  if (editGalleryInputRef.value) {
    editGalleryInputRef.value.value = ''
    editGalleryInputRef.value.click()
  }
}

function onEditPhotoSelected(event) {
  const file = event.target.files?.[0]
  if (!file) return
  revokeEditPreview()
  editDialog.value.newImageFile = file
  editDialog.value.previewUrl = URL.createObjectURL(file)
  editDialog.value.removeImage = false
}

function removeEditPhoto() {
  revokeEditPreview()
  editDialog.value.newImageFile = null
  editDialog.value.removeImage = true
}

function replaceProductInList(updatedProduct) {
  const idx = products.value.findIndex(p => p.id === updatedProduct.id)
  if (idx !== -1) {
    products.value[idx] = updatedProduct
  }
  if (selectedProduct.value?.id === updatedProduct.id) {
    selectedProduct.value = updatedProduct
  }
}

function confirmDelete(product) {
  $q.dialog({
    title: 'Confirm Deletion',
    message: `Delete ${product.name}? This will remove all associated prices.`,
    cancel: true,
    persistent: true
  }).onOk(async () => {
    try {
      await api.delete(`/products/${product.id}`)
      $q.notify({ color: 'positive', message: 'Product deleted' })
      fetchProducts()
    } catch {
      $q.notify({ color: 'negative', message: 'Delete failed' })
    }
  })
}

function formatDate(dateString) {
  if (!dateString) return 'N/A'

  const date = new Date(dateString)
  const today = new Date()

  const isSameDay = (d1, d2) =>
    d1.getDate() === d2.getDate() &&
    d1.getMonth() === d2.getMonth() &&
    d1.getFullYear() === d2.getFullYear()

  const yesterday = new Date()
  yesterday.setDate(today.getDate() - 1)

  if (isSameDay(date, today)) {
    return 'Hoje'
  } else if (isSameDay(date, yesterday)) {
    return 'Ontem'
  } else {
    return date.toLocaleDateString('pt-BR')
  }
}

function openEditDialog(product) {
  revokeEditPreview()
  editDialog.value = {
    show: true,
    loading: false,
    id: product.id,
    name: product.name,
    currentImagePath: product.image_path || '',
    newImageFile: null,
    previewUrl: '',
    removeImage: false
  }
}

async function openEnrichDialog(product) {
  enrichingId.value = product.id
  try {
    const res = await api.get(`/products/lookup/${product.barcode}`)
    if (!res.data?.found) {
      $q.notify({
        color: 'warning',
        message: 'Produto não encontrado nas bases abertas.'
      })
      return
    }

    const suggestedName = res.data.suggested_name || ''
    const imageUrl = res.data.image_url || ''

    enrichDialog.value = {
      show: true,
      loading: false,
      product,
      source: res.data.source || '',
      suggestedName,
      imageUrl,
      applyName: Boolean(suggestedName && suggestedName.trim() !== (product.name || '').trim()),
      applyImage: Boolean(imageUrl)
    }
  } catch {
    $q.notify({
      color: 'negative',
      message: 'Erro ao consultar as bases abertas.'
    })
  } finally {
    enrichingId.value = null
  }
}

async function confirmEnrichProduct() {
  const { product, applyName, applyImage, suggestedName, imageUrl } = enrichDialog.value
  if (!product || (!applyName && !applyImage)) return

  enrichDialog.value.loading = true
  try {
    const res = await api.post(`/products/${product.id}/enrich`, {
      update_name: applyName,
      update_image: applyImage,
      only_missing: false,
      name: applyName ? suggestedName : null,
      image_url: applyImage ? imageUrl : null
    })

    if (res.data?.product) {
      replaceProductInList(res.data.product)
    }

    $q.notify({
      color: res.data?.updated ? 'positive' : 'info',
      message: res.data?.updated
        ? 'Produto atualizado com sucesso!'
        : 'Nenhuma alteração aplicada.'
    })
    enrichDialog.value.show = false
  } catch {
    $q.notify({
      color: 'negative',
      message: 'Erro ao atualizar o produto.'
    })
  } finally {
    enrichDialog.value.loading = false
  }
}

function openBatchDialog() {
  batchCancelled = false
  batchDialog.value = {
    show: true,
    step: 'select',
    mode: 'missing_images',
    current: 0,
    total: 0,
    currentName: '',
    updated: 0,
    notFound: 0,
    skipped: 0,
    cancelled: false
  }
}

function stopBatchEnrich() {
  batchCancelled = true
}

function closeBatchDialog() {
  batchDialog.value.show = false
  fetchProducts()
}

const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms))

async function startBatchEnrich() {
  batchCancelled = false
  batchDialog.value.step = 'running'
  batchDialog.value.updated = 0
  batchDialog.value.notFound = 0
  batchDialog.value.skipped = 0
  batchDialog.value.current = 0
  batchDialog.value.cancelled = false

  let allProducts = []
  try {
    const res = await api.get('/products/')
    allProducts = res.data || []
  } catch {
    $q.notify({ color: 'negative', message: 'Erro ao carregar produtos para atualização.' })
    batchDialog.value.show = false
    return
  }

  batchDialog.value.total = allProducts.length
  const mode = batchDialog.value.mode
  const payload =
    mode === 'missing_images'
      ? { update_name: false, update_image: true, only_missing: true }
      : mode === 'all_images'
        ? { update_name: false, update_image: true, only_missing: false }
        : { update_name: true, update_image: true, only_missing: false }

  for (let i = 0; i < allProducts.length; i++) {
    if (batchCancelled) {
      batchDialog.value.cancelled = true
      break
    }

    const prod = allProducts[i]
    batchDialog.value.current = i + 1
    batchDialog.value.currentName = prod.name

    if (mode === 'missing_images' && prod.image_path) {
      batchDialog.value.skipped += 1
      continue
    }

    try {
      const res = await api.post(`/products/${prod.id}/enrich`, payload)
      if (res.data?.product) {
        replaceProductInList(res.data.product)
      }
      if (res.data?.skipped) {
        batchDialog.value.skipped += 1
      } else if (res.data?.updated) {
        batchDialog.value.updated += 1
      } else if (!res.data?.found) {
        batchDialog.value.notFound += 1
      } else {
        batchDialog.value.skipped += 1
      }
    } catch {
      batchDialog.value.notFound += 1
    }

    if (!batchCancelled && i < allProducts.length - 1) {
      await delay(350)
    }
  }

  batchDialog.value.step = 'done'
}

async function fetchProducts() {
  loading.value = true
  try {
    const isOnlyNumbers = /^\d+$/.test(searchQuery.value)

    if (searchQuery.value && isOnlyNumbers) {
      try {
        const response = await api.get(`/products/barcode/${searchQuery.value}`)
        products.value = [response.data]
      } catch {
        products.value = []
      }
    } else {
      const endpoint = searchQuery.value
        ? `/products/search?q=${encodeURIComponent(searchQuery.value)}`
        : '/products/'
      const response = await api.get(endpoint)
      products.value = response.data
    }
  } catch {
    $q.notify({ color: 'negative', message: 'Error loading products', icon: 'error' })
  } finally {
    loading.value = false
  }
}

async function loadMarkets() {
  try {
    const res = await api.get('/markets/')
    markets.value = res.data
  } catch {
    $q.notify({ color: 'negative', message: 'Error loading markets' })
  }
}

async function showPrices(product) {
  selectedProduct.value = product
  try {
    const response = await api.get(`/prices/product/${product.id}`)
    priceHistory.value = response.data
    priceDialog.value.show = true
  } catch {
    $q.notify({ color: 'negative', message: 'Error loading price history' })
  }
}

async function addNewPrice() {
  if (newPrice.value.market_id === null || newPrice.value.value <= 0) {
    $q.notify({ color: 'warning', message: 'Select a market and a valid price' })
    return
  }

  newPrice.value.loading = true
  try {
    const payload = {
      product_id: Number(selectedProduct.value.id),
      market_id: Number(newPrice.value.market_id),
      price: Number(newPrice.value.value),
      user_id: Number(authStore.userId)
    }
    if (newPrice.value.date && newPrice.value.date.trim() !== '') {
      payload.updated_at = newPrice.value.date
    }
    await api.post('/prices/', payload)

    $q.notify({ color: 'positive', message: 'Price added!' })

    newPrice.value.value = 0
    newPrice.value.date = null
    showPrices(selectedProduct.value)
  } catch (error) {
    console.error('Erro completo:', error.response?.data)
    $q.notify({ color: 'negative', message: 'Failed to record price' })
  } finally {
    newPrice.value.loading = false
  }
}

async function saveProductEdit() {
  if (!editDialog.value.name) return

  editDialog.value.loading = true
  try {
    await api.put(`/products/${editDialog.value.id}`, {
      name: editDialog.value.name
    })

    if (editDialog.value.newImageFile) {
      const compressed = await compressImageFile(editDialog.value.newImageFile)
      const formData = new FormData()
      formData.append('file', compressed)
      await api.post(`/products/${editDialog.value.id}/image`, formData)
    } else if (editDialog.value.removeImage && editDialog.value.currentImagePath) {
      await api.delete(`/products/${editDialog.value.id}/image`)
    }

    revokeEditPreview()
    $q.notify({ color: 'positive', message: 'Product updated successfully' })
    editDialog.value.show = false
    fetchProducts()
  } catch {
    $q.notify({ color: 'negative', message: 'Error updating product' })
  } finally {
    editDialog.value.loading = false
  }
}

onMounted(() => {
  fetchProducts()
  loadMarkets()
})

onBeforeUnmount(() => {
  batchCancelled = true
  revokeEditPreview()
})
</script>

<style scoped>
.product-card {
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}

.product-thumb {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
}

.min-width-0 {
  min-width: 0;
}

.photo-preview-wrapper,
.compare-photo-box {
  overflow: hidden;
  border: 1px solid rgba(0, 0, 0, 0.08);
  padding: 6px;
}

.compare-photo-box {
  height: 132px;
}

.hidden {
  display: none;
}
</style>
