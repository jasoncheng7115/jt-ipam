<script setup lang="ts">
/** 裝置清單的「設定資產資訊」：同一批採購的設備一次填好狀態、採購日、保固與停止支援日。只改勾選的欄位。 */
import { computed, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NCheckbox, NIcon, NModal, NSelect, NSpace, useMessage } from "naive-ui";
import { ArchiveIcon, CancelIcon, SaveIcon } from "@/icons";
import { bulkDeviceLifecycle, type DeviceAssetFields, type DeviceLifecycle } from "@/api/basic";
import { apiErrMsg } from "@/api/client";
import JtDatePicker from "@/components/JtDatePicker.vue";
import { LIFECYCLES } from "@/utils/deviceLifecycle";

const props = defineProps<{ show: boolean; deviceIds: string[] }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "done"): void }>();
const { t } = useI18n();
const msg = useMessage();

const DATES = ["purchased_on", "warranty_until", "support_until", "expires_on"] as const;
type Field = "lifecycle" | (typeof DATES)[number];
const on = reactive<Record<Field, boolean>>({ lifecycle: false, purchased_on: false, warranty_until: false, support_until: false, expires_on: false });
const lifecycle = ref<DeviceLifecycle>("active");
const dates = reactive<Record<(typeof DATES)[number], string | null>>({ purchased_on: null, warranty_until: null, support_until: null, expires_on: null });
const saving = ref(false);
const failed = ref<{ id: string; name?: string; error: string }[]>([]);
const options = computed(() => LIFECYCLES.map((v) => ({ label: t(`devices.life_${v}`), value: v })));
const ready = computed(() => Object.values(on).some(Boolean) && props.deviceIds.length > 0);

watch(() => props.show, (v) => {
  if (!v) return;
  failed.value = [];
  lifecycle.value = "active";
  on.lifecycle = false;
  for (const k of DATES) { on[k] = false; dates[k] = null; }
});

async function submit() {
  saving.value = true;
  failed.value = [];
  try {
    const fields: DeviceAssetFields = {};
    if (on.lifecycle) fields.lifecycle = lifecycle.value;
    for (const k of DATES) if (on[k]) fields[k] = dates[k];
    let updated = 0;
    // 後端一次收 500 台
    for (let i = 0; i < props.deviceIds.length; i += 500) {
      const r = await bulkDeviceLifecycle(props.deviceIds.slice(i, i + 500), fields);
      updated += r.updated;
      failed.value.push(...r.errors);
    }
    msg.success(t("devices.bulk_asset_done", { n: updated }));
    emit("done");
    if (!failed.value.length) emit("update:show", false);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 480px; max-width: calc(100vw - 32px)" data-testid="device-asset-dialog"
           @update:show="(v: boolean) => emit('update:show', v)">
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="20"><ArchiveIcon /></n-icon>
        <span>{{ t("devices.bulk_asset_title", { n: deviceIds.length }) }}</span>
      </n-space>
    </template>
    <p class="hint">{{ t("devices.bulk_asset_hint") }}</p>
    <div class="grid">
      <n-checkbox v-model:checked="on.lifecycle" data-testid="bulk-on-lifecycle">{{ t("devices.lifecycle") }}</n-checkbox>
      <n-select v-model:value="lifecycle" :options="options" :disabled="!on.lifecycle" />
      <template v-for="k in DATES" :key="k">
        <n-checkbox v-model:checked="on[k]" :data-testid="`bulk-on-${k}`">{{ t(`devices.${k}`) }}</n-checkbox>
        <JtDatePicker v-model:formatted-value="dates[k]" type="date" value-format="yyyy-MM-dd" clearable :disabled="!on[k]"
                      :placeholder="t('common.not_specified')" :data-testid="`bulk-${k}`" />
      </template>
    </div>
    <n-alert v-if="failed.length" type="warning" style="margin-top: 12px" :title="t('devices.bulk_asset_failed', { n: failed.length })">
      <div v-for="f in failed.slice(0, 20)" :key="f.id">{{ f.name ?? f.id }}：{{ t(`devices.bulk_err_${f.error}`) }}</div>
    </n-alert>
    <n-space justify="end" style="margin-top: 16px">
      <n-button @click="emit('update:show', false)">
        <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
      </n-button>
      <n-button type="primary" :disabled="!ready || saving" :loading="saving" data-testid="device-asset-save" @click="submit">
        <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
      </n-button>
    </n-space>
  </n-modal>
</template>

<style scoped>
.hint { margin: 0 0 12px; font-size: 13px; opacity: .7; }
.grid { display: grid; grid-template-columns: max-content minmax(0, 1fr); align-items: center; gap: 12px 16px; }
</style>
