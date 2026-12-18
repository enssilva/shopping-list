<template>
  <q-page class="q-pa-md">
    <div class="row items-center q-mb-md">
      <q-btn
        flat
        round
        dense
        icon="arrow_back"
        @click="goBack"
        class="q-mr-sm"
      >
        <q-tooltip>Go Back</q-tooltip>
      </q-btn>
      <div class="text-h5">Add Product</div>
    </div>

    <q-form ref="myForm" @submit="saveAll" class="q-gutter-y-md">
      <q-select
        v-model="selectedList"
        :options="userLists"
        option-label="name"
        label="Select your Shopping List (Optional)"
        outlined
        clearable
        class="q-mb-md"
      />

      <BarcodeScanner ref="scannerRef" @detected="onProductDetected" />

      <div v-if="scannedBarcode" class="flex justify-center q-mt-sm">
        <q-btn
          flat
          color="grey-7"
          icon="refresh"
          label="Clear / Rescan"
          @click="resetPage"
        />
      </div>

      <q-card v-if="scannedBarcode || productExists" flat bordered>
        <q-card-section class="q-gutter-y-md">
          <div :class="isEanValid ? 'text-positive' : 'text-negative'" class="text-subtitle2">
            Barcode: {{ scannedBarcode }}
            <q-icon :name="isEanValid ? 'check_circle' : 'warning'" />
            <span v-if="!isEanValid" class="q-ml-xs">(Invalid barcode check digit)</span>
          </div>

          <div v-if="isLookingUp" class="row items-center q-gutter-x-sm text-primary text-caption">
            <q-spinner-dots size="20px" />
            <span>Buscando informações nas bases abertas...</span>
          </div>
          <div v-else-if="lookupSource" class="text-caption text-positive">
            <q-icon name="cloud_done" class="q-mr-xs" />
            Informações sugeridas por {{ lookupSource }} (você pode editar)
          </div>
          <div v-else-if="lookupNotFound" class="text-caption text-grey-7">
            <q-icon name="info" class="q-mr-xs" />
            Produto não encontrado nas bases abertas. Preencha manualmente.
          </div>

          <!-- Product Photo Preview & Manual Upload Controls -->
          <div class="q-gutter-y-sm">
            <div v-if="activePhotoPreview" class="photo-preview-wrapper bg-grey-1 rounded-borders">
              <q-img
                :src="activePhotoPreview"
                fit="contain"
                style="max-height: 180px; width: 100%"
              />
            </div>

            <div v-if="!productExists" class="row q-col-gutter-xs items-center">
              <div class="col-auto">
                <q-btn
                  outline
                  dense
                  no-caps
                  size="sm"
                  color="primary"
                  icon="photo_camera"
                  label="Tirar foto"
                  @click="triggerCameraInput"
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
                  @click="triggerGalleryInput"
                />
              </div>
              <div v-if="manualPhotoPreviewUrl || lookupImageUrl" class="col-auto">
                <q-btn
                  flat
                  dense
                  no-caps
                  size="sm"
                  color="negative"
                  icon="delete"
                  label="Remover foto"
                  @click="clearSelectedPhoto"
                />
              </div>
            </div>

            <input
              ref="cameraInputRef"
              type="file"
              accept="image/*"
              capture="environment"
              class="hidden"
              @change="onManualPhotoSelected"
            />
            <input
              ref="galleryInputRef"
              type="file"
              accept="image/*"
              class="hidden"
              @change="onManualPhotoSelected"
            />
          </div>

          <q-input
            v-model="productForm.name"
            label="Product Name *"
            outlined
            :rules="[
              val => !!val || 'Name is required',
              () => isEanValid || 'Check digit is invalid.'
            ]"
            :disable="productExists"
          />

          <q-select
            v-model="productForm.market_id"
            :options="markets"
            option-value="id"
            option-label="name"
            emit-value
            map-options
            label="Market (Optional)"
            outlined
            clearable
          />

          <q-input
            v-model.number="productForm.price"
            label="Price (Optional)"
            type="number"
            step="0.01"
            outlined
            clearable
          />

          <q-btn
            label="Save Product"
            type="submit"
            color="primary"
            class="full-width"
            :loading="isSaving"
            :disable="!isEanValid"
          />
        </q-card-section>
      </q-card>
    </q-form>
  </q-page>
</template>

<script setup>
import { ref, onMounted, computed, onBeforeUnmount } from 'vue'
import { api } from 'src/boot/axios'
import { useAuthStore } from 'src/stores/auth'
import { useQuasar } from 'quasar'
import BarcodeScanner from 'src/components/BarcodeScanner.vue'
import { isValidGtinCheckDigit } from 'src/utils/barcode'
import { compressImageFile } from 'src/utils/image'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'

const $q = useQuasar()
const authStore = useAuthStore()

// State
const userLists = ref([])
const selectedList = ref(null)
const loadingLists = ref(false)
const scannedBarcode = ref('')
const productExists = ref(false)
const isSaving = ref(false)
const markets = ref([])

// Open DB Lookup & Photo State
const isLookingUp = ref(false)
const lookupSource = ref('')
const lookupImageUrl = ref('')
const lookupNotFound = ref(false)
const existingImagePath = ref('')
const manualPhotoFile = ref(null)
const manualPhotoPreviewUrl = ref('')
const cameraInputRef = ref(null)
const galleryInputRef = ref(null)

const productForm = ref({
  name: '',
  market_id: null,
  price: 0,
  product_id: null
})

const route = useRoute()
const router = useRouter()

// Validação EAN-8, UPC-A e EAN-13
const isEanValid = computed(() => isValidGtinCheckDigit(scannedBarcode.value))

const activePhotoPreview = computed(
  () => manualPhotoPreviewUrl.value || lookupImageUrl.value || existingImagePath.value || ''
)

const scannerRef = ref(null)
const myForm = ref(null)

const hasUnsavedChanges = computed(() => {
  return (scannedBarcode.value && scannedBarcode.value.length > 0) ||
         productForm.value.name.length > 0 ||
         (productForm.value.price > 0 && productForm.value.price !== null) ||
         productForm.value.market_id !== null ||
         manualPhotoFile.value !== null
})

const handleBeforeUnload = (event) => {
  if (hasUnsavedChanges.value && !isSaving.value) {
    event.preventDefault()
    event.returnValue = ''
  }
}

function revokeManualPreview() {
  if (manualPhotoPreviewUrl.value) {
    URL.revokeObjectURL(manualPhotoPreviewUrl.value)
    manualPhotoPreviewUrl.value = ''
  }
}

function clearLookupAndPhotoState() {
  isLookingUp.value = false
  lookupSource.value = ''
  lookupImageUrl.value = ''
  lookupNotFound.value = false
  existingImagePath.value = ''
  manualPhotoFile.value = null
  revokeManualPreview()
}

function triggerCameraInput() {
  if (cameraInputRef.value) {
    cameraInputRef.value.value = ''
    cameraInputRef.value.click()
  }
}

function triggerGalleryInput() {
  if (galleryInputRef.value) {
    galleryInputRef.value.value = ''
    galleryInputRef.value.click()
  }
}

function onManualPhotoSelected(event) {
  const file = event.target.files?.[0]
  if (!file) return
  revokeManualPreview()
  manualPhotoFile.value = file
  manualPhotoPreviewUrl.value = URL.createObjectURL(file)
}

function clearSelectedPhoto() {
  manualPhotoFile.value = null
  revokeManualPreview()
  lookupImageUrl.value = ''
}

async function lookupOpenDatabases(barcode) {
  isLookingUp.value = true
  lookupSource.value = ''
  lookupNotFound.value = false

  try {
    const res = await api.get(`/products/lookup/${barcode}`)
    if (scannedBarcode.value !== barcode) return

    if (res.data?.found) {
      lookupSource.value = res.data.source || 'Open Food Facts'
      if (!productForm.value.name && res.data.suggested_name) {
        productForm.value.name = res.data.suggested_name
      }
      if (!manualPhotoFile.value && res.data.image_url) {
        lookupImageUrl.value = res.data.image_url
      }
    } else {
      lookupNotFound.value = true
    }
  } catch (err) {
    console.warn('Open DB lookup failed:', err)
  } finally {
    if (scannedBarcode.value === barcode) {
      isLookingUp.value = false
    }
  }
}

async function loadInitialData() {
  loadingLists.value = true
  try {
    const [listsRes, marketsRes] = await Promise.all([
      api.get(`/lists/${authStore.userId}`),
      api.get('/markets/')
    ])
    userLists.value = listsRes.data
    markets.value = marketsRes.data
    const listIdFromUrl = route.params.listId
    if (listIdFromUrl) {
      selectedList.value = userLists.value.find(l => l.id === parseInt(listIdFromUrl))
    }
  } catch {
    $q.notify({ color: 'negative', message: 'Error loading lists or markets' })
  } finally {
    loadingLists.value = false
  }
}

function onProductDetected(data) {
  clearLookupAndPhotoState()
  scannedBarcode.value = data.barcode || data.product.barcode
  productExists.value = data.exists

  if (data.exists) {
    productForm.value.name = data.product.name
    productForm.value.product_id = data.product.id
    existingImagePath.value = data.product.image_path || ''
  } else {
    productForm.value.name = ''
    productForm.value.product_id = null
    if (isEanValid.value) {
      lookupOpenDatabases(scannedBarcode.value)
    }
  }
}

async function saveAll() {
  const success = await myForm.value.validate()
  if (!success) return

  isSaving.value = true
  try {
    let productId = productForm.value.product_id

    // 1. Criação/Identificação do Produto
    if (!productExists.value) {
      const prodRes = await api.post('/products/', {
        name: productForm.value.name,
        barcode: scannedBarcode.value,
        image_url: manualPhotoFile.value ? null : (lookupImageUrl.value || null)
      })
      productId = prodRes.data.id

      if (manualPhotoFile.value) {
        try {
          const compressed = await compressImageFile(manualPhotoFile.value)
          const formData = new FormData()
          formData.append('file', compressed)
          await api.post(`/products/${productId}/image`, formData)
        } catch (imgErr) {
          console.warn('Product saved, but manual image upload failed:', imgErr)
          $q.notify({
            color: 'warning',
            message: 'Produto salvo, mas não foi possível enviar a foto.'
          })
        }
      }
    }

    // 2. Preço (Opcional)
    if (productForm.value.market_id && productForm.value.price > 0) {
      await api.post('/prices/', {
        product_id: productId,
        market_id: productForm.value.market_id,
        price: productForm.value.price,
        user_id: authStore.userId
      })
    }

    // 3. Lista (Opcional)
    if (selectedList.value?.id) {
      try {
        await api.post('/lists/items', {
          shopping_list_id: selectedList.value.id,
          product_id: productId,
          quantity: 1
        })
      } catch (listErr) {
        console.warn('Product saved, but failed to add to list', listErr)
      }
    }

    $q.notify({ color: 'positive', message: 'Product saved successfully!' })
    resetPage()
  } catch (error) {
    console.error(error)
    $q.notify({ color: 'negative', message: 'Failed to save product' })
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  loadInitialData()
  window.addEventListener('beforeunload', handleBeforeUnload)
})

onBeforeRouteLeave((to, from, next) => {
  if (hasUnsavedChanges.value && !isSaving.value) {
    $q.dialog({
      title: 'Unsaved Changes',
      message: 'You have started filling out the product data. Are you sure you want to leave and discard these changes?',
      persistent: true,
      ok: {
        label: 'Discard',
        color: 'negative',
        flat: true
      },
      cancel: {
        label: 'Stay',
        color: 'primary',
        flat: true
      }
    }).onOk(() => {
      next()
    }).onCancel(() => {
      next(false)
    })
  } else {
    next()
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload)
  revokeManualPreview()
})

function resetPage() {
  scannedBarcode.value = ''
  clearLookupAndPhotoState()

  productForm.value = {
    name: '',
    price: 0,
    market_id: null,
    product_id: null
  }

  productExists.value = false

  if (scannerRef.value) {
    scannerRef.value.reset()
  }

  if (myForm.value) {
    myForm.value.resetValidation()
  }
}

function goBack() {
  router.back()
}
</script>

<style scoped>
.photo-preview-wrapper {
  overflow: hidden;
  border: 1px solid rgba(0, 0, 0, 0.08);
  padding: 6px;
}

.hidden {
  display: none;
}
</style>
