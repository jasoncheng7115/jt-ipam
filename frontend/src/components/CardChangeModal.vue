<script setup lang="ts">
/** 已安裝的卡：換槽、改對應埠、改序號與備註、拆下。前後三種都先跑 dry_run，看過影響才套用。 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NForm, NFormItem, NIcon, NInput, NModal, NSelect, NSpace, NSpin, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { mapCardPorts, moveCard, removeCard, updateCard, type CardPlan, type DeviceBay, type ExistingPort } from "@/api/deviceCards";
import CardPlanEffects from "@/components/CardPlanEffects.vue";
import CardPortMap from "@/components/CardPortMap.vue";
import { CancelIcon, DeleteIcon, LinkIcon, MoveIcon, SaveIcon } from "@/icons";

export type ChangeMode = "move" | "map" | "edit" | "remove";
const props = defineProps<{ show: boolean; mode: ChangeMode; deviceId: string; bay: DeviceBay | null; bays: DeviceBay[] }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "done"): void }>();
const { t } = useI18n();
const msg = useMessage();
const card = computed(() => props.bay?.card ?? null);
const target = ref<string | null>(null), map = ref<Record<number, string | null>>({}), serial = ref(""), notes = ref(""), deleteCables = ref(false);
const plan = ref<CardPlan | null>(null), error = ref(""), planning = ref(false), saving = ref(false);
/** 換得過去的槽：同一種、空的、放得下 */
const targets = computed(() => props.bays.filter((b) => !b.missing && !b.card && b.kind === card.value?.card.kind && !b.covered_by && !(b.height === "lp" && card.value?.card.height === "fh"))
  .map((b) => ({ label: b.label === b.name ? b.label : `${b.label} (${b.name})`, value: b.key })));
const own = computed<ExistingPort[]>(() => (card.value?.ports ?? []).map((p) => ({ id: p.id, name: p.name, mac_address: p.mac_address, origin: p.origin, cabled: p.cables.length > 0 })));
/** 卡自己的埠只有原本那些；現有的埠從預覽拿 */
const existing = computed(() => [...own.value, ...(plan.value?.existing ?? []).filter((p) => !own.value.some((o) => o.id === p.id))]);
const rows = computed(() => (plan.value?.ports ?? []).map((p) => ({ no: p.no, ...(props.bay?.kind === "mb" ? { label: p.default_name ?? p.name } : {}), default_name: p.default_name ?? p.name, media: p.media, type: p.type })));
const picks = () => Object.entries(map.value).map(([no, port_id]) => ({ no: Number(no), port_id }));

let seq = 0;
async function run(dry_run: boolean): Promise<CardPlan | null> {
  const id = card.value!.id;
  if (props.mode === "remove") return removeCard(props.deviceId, id, { delete_cables: deleteCables.value, dry_run });
  if (props.mode === "move") return target.value ? moveCard(props.deviceId, id, { bay_key: target.value, dry_run }) : null;
  return mapCardPorts(props.deviceId, id, { ports: picks(), delete_cables: deleteCables.value, dry_run });
}
async function preview() {
  if (!card.value || props.mode === "edit") return;
  const mine = ++seq;
  planning.value = true; error.value = "";
  try { const r = await run(true); if (mine === seq) plan.value = r; }
  catch (e) { if (mine === seq) error.value = apiErrMsg(e); }
  finally { if (mine === seq) planning.value = false; }
}
watch(() => props.show, (v) => {
  if (!v || !card.value) return;
  plan.value = null; error.value = ""; deleteCables.value = false; serial.value = card.value.serial ?? ""; notes.value = card.value.notes ?? "";
  target.value = targets.value.length === 1 ? targets.value[0].value : null;
  map.value = Object.fromEntries(card.value.ports.map((p) => [p.no, p.id]));
  void preview();
}, { immediate: true });
watch([target, deleteCables], () => { if (props.show) void preview(); });
function onMap(v: Record<number, string | null>) { map.value = v; void preview(); }

async function apply() {
  if (!card.value) return;
  saving.value = true;
  try {
    if (props.mode === "edit") await updateCard(props.deviceId, card.value.id, { serial: serial.value.trim() || null, notes: notes.value.trim() || null });
    else await run(false);
    msg.success(t(`cards.done_${props.mode}`));
    emit("update:show", false); emit("done");
  } catch (e) { msg.error(apiErrMsg(e), { duration: 8000, closable: true }); }
  finally { saving.value = false; }
}
const icon = computed(() => ({ move: MoveIcon, map: LinkIcon, edit: SaveIcon, remove: DeleteIcon })[props.mode]);
const ready = computed(() => props.mode === "edit" || (!!plan.value && !error.value && !planning.value));
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 560px; max-width: 96vw" :mask-closable="!saving" :title="bay ? t(`cards.title_${mode}`, { slot: bay.label }) : ''" data-testid="card-change"
           @update:show="(v: boolean) => emit('update:show', v)">
    <div v-if="card" class="cc">
      <b>{{ `${card.card.manufacturer} ${card.card.model}`.trim() }}</b>
      <n-form v-if="mode === 'edit'" label-placement="top" :show-feedback="false">
        <n-form-item :label="t('cards.serial')"><n-input v-model:value="serial" :maxlength="128" data-testid="card-serial" /></n-form-item>
        <n-form-item :label="t('common.description')" style="margin-top: 10px"><n-input v-model:value="notes" type="textarea" :rows="3" :maxlength="2000" /></n-form-item>
      </n-form>
      <template v-else>
        <n-form-item v-if="mode === 'move'" :label="t('cards.move_to')" :show-feedback="false">
          <n-select v-model:value="target" :options="targets" :placeholder="t(targets.length ? 'common.select' : 'cards.no_free_slot')" :disabled="!targets.length || saving" data-testid="card-target" />
        </n-form-item>
        <CardPortMap v-if="mode === 'map' && rows.length" :rows="rows" :value="map" :existing="existing" :hints="plan?.mac_hints" :disabled="saving" @update:value="onMap" />
        <n-alert v-if="error" type="error">{{ error }}</n-alert>
        <n-spin :show="planning"><CardPlanEffects v-if="plan" v-model:delete-cables="deleteCables" :plan="plan" :busy="planning || saving" /><div v-else style="min-height: 32px" /></n-spin>
      </template>
    </div>
    <template #footer>
      <n-space justify="end">
        <n-button :disabled="saving" @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button :type="mode === 'remove' ? 'error' : 'primary'" :loading="saving" :disabled="!ready || saving" data-testid="card-change-apply" @click="apply">
          <template #icon><n-icon><component :is="icon" /></n-icon></template>{{ t(`cards.do_${mode}`) }}
        </n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.cc { display: grid; gap: 12px; }
</style>
