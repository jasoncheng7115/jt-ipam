<script setup lang="ts">
/** 型號照片（要帶登入權杖抓，所以不能直接寫 <img src>）。沒有照片就不佔位置。 */
import { ref, watch } from "vue";
import { imageRevision, modelImageUrl } from "@/api/deviceModels";

const props = defineProps<{ modelId: string; side: "front" | "rear"; alt?: string; version?: string | null }>();
const url = ref<string | null>(null);
watch(() => [props.modelId, props.side, props.version, imageRevision.value], async () => {
  const id = props.modelId, side = props.side;
  const u = await modelImageUrl(id, side);
  if (id === props.modelId && side === props.side) url.value = u;
}, { immediate: true });
</script>

<template>
  <img v-if="url" :src="url" :alt="alt ?? ''" class="model-photo" draggable="false">
</template>
