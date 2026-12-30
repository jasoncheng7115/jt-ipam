<script setup lang="ts">
/** 「已更換」：耗材（UPS 電池、濾網、零食包）換了新的，照更換週期帶出下一次的到期日，確認後存檔。 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NFormItem, NIcon, NInputNumber, NModal, NSpace, useMessage } from "naive-ui";
import { CancelIcon, ReplaceIcon, SaveIcon } from "@/icons";
import { updateDevice, type Device } from "@/api/basic";
import { apiErrMsg } from "@/api/client";
import JtDatePicker from "@/components/JtDatePicker.vue";
import { nextExpiry } from "@/utils/deviceLifecycle";

const props = defineProps<{ show: boolean; device: Device }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "done"): void }>();
const { t } = useI18n();
const msg = useMessage();
const day = ref<string | null>(null), months = ref<number | null>(null), saving = ref(false);
watch(() => props.show, (v) => { if (v) { months.value = props.device.replace_months; day.value = months.value ? nextExpiry(months.value) : null; } });
function onMonths(n: number | null) { if (n) day.value = nextExpiry(n); }
async function save() {
  saving.value = true;
  try {
    await updateDevice(props.device.id, { expires_on: day.value, replace_months: months.value });
    msg.success(t("devices.replaced_done"));
    emit("done"); emit("update:show", false);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 440px; max-width: calc(100vw - 32px)" data-testid="replaced-dialog" @update:show="(v: boolean) => emit('update:show', v)">
    <template #header><n-space align="center" :wrap-item="false"><n-icon :size="20"><ReplaceIcon /></n-icon><span>{{ t("devices.replaced_title", { name: device.name }) }}</span></n-space></template>
    <p class="hint">{{ t("devices.replaced_hint") }}</p>
    <n-form-item :label="t('devices.replace_months')">
      <n-input-number v-model:value="months" :min="1" :max="120" :precision="0" clearable style="width: 100%" :placeholder="t('common.not_specified')" data-testid="replaced-months" @update:value="onMonths" />
    </n-form-item>
    <n-form-item :label="t('devices.replaced_next')">
      <JtDatePicker v-model:formatted-value="day" type="date" value-format="yyyy-MM-dd" clearable style="width: 100%" :placeholder="t('common.not_specified')" data-testid="replaced-date" />
    </n-form-item>
    <n-space justify="end">
      <n-button @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
      <n-button type="primary" :disabled="!day || saving" :loading="saving" data-testid="replaced-save" @click="save"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}</n-button>
    </n-space>
  </n-modal>
</template>

<style scoped>
.hint { margin: 0 0 12px; font-size: 13px; opacity: .7; }
</style>
