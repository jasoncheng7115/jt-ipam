<script setup lang="ts">
/** 選主機板的背板：左邊挑一塊最像的（站台用過的、內建的），右邊直接拖拉改成跟手上那張一樣，下面看會建立、沿用哪些連接埠。 */
import { computed, ref, shallowRef, toRaw, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NEmpty, NFormItem, NIcon, NInput, NModal, NSelect, NSpace, NSpin, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { installCard, pickCards, replaceCard, type CardModel, type CardPlan, type CardSource, type DeviceBay } from "@/api/deviceCards";
import BoardEditor from "@/components/BoardEditor.vue";
import BoardPicture from "@/components/BoardPicture.vue";
import CardPlanEffects from "@/components/CardPlanEffects.vue";
import CardPortMap from "@/components/CardPortMap.vue";
import type { BoardPart } from "@/faceplate/board";
import { CancelIcon, SaveIcon, SearchIcon } from "@/icons";
import { looseMatch } from "@/utils/looseMatch";

const props = defineProps<{ show: boolean; deviceId: string; bay: DeviceBay | null }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "done"): void }>();
const { t } = useI18n();
const msg = useMessage();
const GROUPS = ["desktop", "itx", "workstation", "server", "industrial"] as const;

const used = ref<CardModel[]>([]), builtin = ref<CardModel[]>([]), loading = ref(false), saving = ref(false), planning = ref(false);
const group = ref<string>(""), find = ref("");
const hit = (c: CardModel) => looseMatch(find.value, `${c.manufacturer} ${c.model}`);
const base = shallowRef<{ key: string; name: string; panel: BoardPart[]; source: CardSource } | null>(null);
const parts = shallowRef<BoardPart[]>([]), name = ref("");
const plan = ref<CardPlan | null>(null), planError = ref(""), map = ref<Record<number, string | null>>({}), deleteCables = ref(false);
const installed = computed(() => props.bay?.card ?? null);
const keyOf = (c: CardModel) => c.id ?? c.builtin ?? "";
const sourceOf = (c: CardModel): CardSource => (c.id ? { card_model_id: c.id } : { builtin: c.builtin! });

const groups = computed(() => [{ k: "used", items: used.value }, ...GROUPS.map((k) => ({ k, items: builtin.value.filter((c) => c.group === k) }))].map((g) => ({ ...g, items: g.items.filter(hit) })).filter((g) => g.items.length && (!group.value || g.k === group.value)));
const groupOpts = computed(() => [{ label: t("cards.board_all"), value: "" }, ...(used.value.length ? ["used", ...GROUPS] : GROUPS).map((k) => ({ label: t(k === "used" ? "cards.group_used" : `cards.board_group_${k}`), value: k as string }))]);

let seq = 0, timer: ReturnType<typeof setTimeout> | null = null;
async function load() {
  loading.value = true;
  try { const r = await pickCards("mb"); used.value = r.used.filter((c) => c.used && c.panel?.length); builtin.value = r.builtin; }
  catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}
watch(() => props.show, (v) => {
  if (timer) clearTimeout(timer);
  seq++;
  if (!v) return;
  group.value = find.value = ""; base.value = null; parts.value = []; name.value = ""; plan.value = null; planError.value = ""; map.value = {}; deleteCables.value = false; planning.value = false;
  if (installed.value?.card.panel) choose(installed.value.card);
  void load();
}, { immediate: true });
function choose(c: CardModel) {
  base.value = { key: keyOf(c), name: `${c.manufacturer} ${c.model}`.trim(), panel: toRaw(c.panel) ?? [], source: sourceOf(c) };
  parts.value = base.value.panel; name.value = base.value.name; plan.value = null;
  void preview();
}
/** 沒改過就用原本那一塊；改過排列或名稱就存成這個站台自己的一塊 */
const changed = computed(() => !!base.value && (parts.value !== base.value.panel && JSON.stringify(parts.value) !== JSON.stringify(base.value.panel) || name.value.trim() !== base.value.name));
const source = computed<CardSource | null>(() => (!base.value ? null : changed.value ? { custom: { name: name.value.trim(), panel: parts.value } } : base.value.source));
const complete = computed(() => !!parts.value.length && !!name.value.trim());
/** 已經裝著、而且什麼都沒改 */
const same = computed(() => !!installed.value && !changed.value && base.value?.key === installed.value.card.id);
const picks = () => Object.entries(map.value).filter(([no]) => plan.value?.ports.some((p) => p.no === Number(no))).map(([no, port_id]) => ({ no: Number(no), port_id }));

async function run(dry_run: boolean, ports = picks()): Promise<CardPlan> {
  return installed.value
    ? replaceCard(props.deviceId, installed.value.id, { card: source.value!, serial: installed.value.serial, notes: installed.value.notes, delete_cables: deleteCables.value, dry_run })
    : installCard(props.deviceId, { card: source.value!, bay_key: props.bay!.key, ports, dry_run });
}
/** `keepMap`：使用者改了對應，照他的；改了零件之後第幾孔就不一樣了，重新建議 */
async function preview(keepMap = false) {
  if (!source.value || !props.bay || !complete.value) { plan.value = null; planning.value = false; return; }
  const mine = ++seq;
  planning.value = true; planError.value = "";
  try {
    const r = await run(true, keepMap ? picks() : []);
    if (mine !== seq) return;
    plan.value = r;
    if (!keepMap) map.value = Object.fromEntries(r.ports.map((p) => [p.no, p.port_id]));
  } catch (e) { if (mine === seq) { planError.value = apiErrMsg(e); if (!keepMap) plan.value = null; } }
  finally { if (mine === seq) planning.value = false; }
}
/** 拖拉與打字停下來才問伺服器；在那之前先不給套用 */
function later() { seq++; planning.value = true; if (timer) clearTimeout(timer); timer = setTimeout(() => void preview(), 350); }
function onParts(v: BoardPart[]) { parts.value = v; later(); }
function onName(v: string) { name.value = v; later(); }
function onMap(v: Record<number, string | null>) { map.value = v; void preview(true); }
watch(deleteCables, () => { if (props.show && source.value) void preview(true); });

async function apply() {
  if (!props.bay || !source.value) return;
  saving.value = true;
  try {
    await run(false);
    msg.success(t("cards.board_saved"));
    emit("update:show", false); emit("done");
  } catch (e) { msg.error(apiErrMsg(e), { duration: 8000, closable: true }); }
  finally { saving.value = false; }
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 1120px; max-width: 96vw" :mask-closable="false" :title="t(installed ? 'cards.board_edit' : 'cards.board_pick')" data-testid="board-picker" @update:show="(v: boolean) => emit('update:show', v)">
    <div class="bp">
      <div class="bp-list">
        <n-input v-model:value="find" size="small" clearable :placeholder="t('cards.board_search')" data-testid="board-search"><template #prefix><n-icon><SearchIcon /></n-icon></template></n-input>
        <n-select v-model:value="group" size="small" :options="groupOpts" data-testid="board-group" />
        <n-spin :show="loading">
          <div class="bp-scroll">
            <template v-for="g in groups" :key="g.k">
              <div class="bp-group">{{ t(g.k === "used" ? "cards.group_used" : `cards.board_group_${g.k}`) }}</div>
              <button v-for="c in g.items" :key="keyOf(c)" type="button" class="bp-item" :class="{ on: base?.key === keyOf(c) }" :disabled="saving" :data-testid="`board-pick-${keyOf(c)}`" @click="choose(c)">
                <BoardPicture :panel="c.panel ?? []" /><span>{{ c.model }}</span>
              </button>
            </template>
            <n-empty v-if="!loading && !groups.length" size="small" />
          </div>
        </n-spin>
      </div>

      <div class="bp-side">
        <div v-if="!base" class="bp-hint">{{ t("cards.board_pick_first") }}</div>
        <template v-else>
          <n-form-item :label="t('cards.board_name')" :show-feedback="false" label-placement="top"><n-input :value="name" size="small" :maxlength="120" :status="name.trim() ? undefined : 'error'" :disabled="saving" :placeholder="t('cards.board_name_ph')" data-testid="board-name" @update:value="onName" /></n-form-item>
          <BoardEditor :parts="parts" :disabled="saving" @update:parts="onParts" />
          <n-alert v-if="planError" type="error" data-testid="card-plan-error">{{ planError }}</n-alert>
          <n-spin :show="planning && !plan">
            <div class="bp-plan">
              <template v-if="plan && !same">
                <template v-if="!installed && plan.ports.length && plan.existing?.length">
                  <span class="bp-label">{{ t("cards.board_map") }}</span>
                  <CardPortMap :rows="plan.ports.map((p) => ({ no: p.no, label: p.default_name ?? p.name, default_name: p.default_name ?? p.name, media: p.media }))" :value="map" :existing="plan.existing" :hints="plan.mac_hints" :disabled="saving" @update:value="onMap" />
                </template>
                <span class="bp-label">{{ t("cards.effects") }}</span>
                <CardPlanEffects v-model:delete-cables="deleteCables" :plan="plan" :busy="planning || saving" />
              </template>
            </div>
          </n-spin>
        </template>
      </div>
    </div>
    <template #footer>
      <n-space justify="end">
        <n-button :disabled="saving" @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="saving" :disabled="!plan || !!planError || planning || saving || same || !complete" data-testid="board-apply" @click="apply"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}</n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.bp { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); gap: 18px; }
.bp-list { display: grid; gap: 8px; align-content: start; min-width: 0; }
.bp-side { border-left: 1px solid var(--n-border-color, rgba(127, 127, 127, .25)); padding-left: 18px; min-width: 0; display: grid; gap: 12px; align-content: start; }
.bp-scroll { max-height: 62vh; overflow-y: auto; min-height: 120px; padding-right: 4px; }
.bp-group { font-size: 12px; opacity: 0.65; margin: 8px 0 4px; }
.bp-item { display: grid; gap: 4px; width: 100%; padding: 6px; border: 1px solid transparent; border-radius: 6px; background: none; color: inherit; font: inherit; font-size: 12px; text-align: left; cursor: pointer; content-visibility: auto; contain-intrinsic-size: auto 290px auto 110px; }
.bp-item span { overflow-wrap: anywhere; }
.bp-item:hover:not(:disabled) { background: rgba(127, 127, 127, 0.1); }
.bp-item.on { border-color: var(--primary-color, #18a058); background: rgba(24, 160, 88, 0.1); }
.bp-hint { padding: 60px 0; text-align: center; font-size: 13px; opacity: .65; }
.bp-plan { display: grid; gap: 10px; min-height: 24px; }
.bp-label { font-size: 12px; opacity: 0.7; }
@media (max-width: 800px) {
  .bp { grid-template-columns: minmax(0, 1fr); }
  .bp-side { border-left: 0; padding-left: 0; border-top: 1px solid var(--n-border-color, rgba(127, 127, 127, .25)); padding-top: 14px; }
  .bp-scroll { max-height: 30vh; }
}
</style>
