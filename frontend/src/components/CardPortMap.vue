<script setup lang="ts">
/** 卡片的每一孔對應到哪個連接埠：用現有的，或由系統新增。MAC 連號的一組可以一次帶入。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon, NSelect } from "naive-ui";
import type { ExistingPort } from "@/api/deviceCards";
import { LinkIcon } from "@/icons";

const props = defineProps<{ rows: { no: number; /** 這一孔印在板子上的名稱（沒給就顯示第幾孔） */ label?: string; default_name: string; media?: string | null; /** 網路孔或序列埠；沒給就當網路孔 */ type?: string }[]; value: Record<number, string | null>; existing: ExistingPort[]; hints?: ExistingPort[][]; disabled?: boolean }>();
const emit = defineEmits<{ (e: "update:value", v: Record<number, string | null>): void }>();
const { t } = useI18n();
const NEW = "";
const label = (p: ExistingPort) => [p.name, p.mac_address, p.cabled ? t("cards.cabled") : ""].filter(Boolean).join(" · ");
/** 每一孔能選的：別的孔已經選走的不列 */
const options = computed(() => Object.fromEntries(props.rows.map((r) => {
  const taken = new Set(Object.entries(props.value).filter(([no]) => Number(no) !== r.no).map(([, id]) => id));
  return [r.no, [{ label: t("cards.port_new", { name: r.default_name }), value: NEW }, ...props.existing.filter((p) => !taken.has(p.id)).map((p) => ({ label: label(p), value: p.id }))]];
})));
const set = (no: number, id: string) => emit("update:value", { ...props.value, [no]: id || null });
/** MAC 連號的一組照順序放進網路孔；序列埠沒有 MAC，維持原本選的 */
function useHint(g: ExistingPort[]) {
  const ids = g.map((p) => p.id), nets = props.rows.filter((r) => (r.type ?? "network") === "network").map((r) => r.no);
  emit("update:value", Object.fromEntries(props.rows.map(({ no }) => { const i = nets.indexOf(no), had = props.value[no] ?? null; return [no, i >= 0 ? ids[i] ?? null : had && ids.includes(had) ? null : had]; })));
}
</script>

<template>
  <div class="cpm" :class="{ named: rows.some((r) => r.label) }" data-testid="card-port-map">
    <div v-for="r in rows" :key="r.no" class="cpm-row">
      <span class="cpm-no">{{ r.label ?? r.no }}</span>
      <n-select size="small" filterable :value="value[r.no] ?? NEW" :options="options[r.no]" :disabled="disabled" :data-testid="`card-port-${r.no}`" @update:value="(v: string) => set(r.no, v)" />
    </div>
    <div v-for="(g, i) in hints ?? []" :key="i" class="cpm-hint">
      <n-button size="tiny" :disabled="disabled" data-testid="card-mac-hint" @click="useHint(g)"><template #icon><n-icon><LinkIcon /></n-icon></template>{{ t("cards.mac_hint", { names: g.map((p) => p.name).join(" / ") }) }}</n-button>
    </div>
  </div>
</template>

<style scoped>
.cpm { display: grid; gap: 6px; }
.cpm-row { display: grid; grid-template-columns: 26px minmax(0, 1fr); align-items: center; gap: 6px; }
.cpm.named .cpm-row { grid-template-columns: minmax(60px, 110px) minmax(0, 1fr); }
.cpm-no { overflow-wrap: anywhere; text-align: right; opacity: 0.65; font-variant-numeric: tabular-nums; }
.cpm-hint :deep(.n-button__content) { white-space: normal; text-align: left; }
.cpm-hint :deep(.n-button) { height: auto; padding: 4px 8px; }
</style>
