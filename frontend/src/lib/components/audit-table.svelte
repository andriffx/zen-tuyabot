<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import {
		Select,
		SelectContent,
		SelectItem,
		SelectTrigger,
		SelectValue
	} from '#lib/components/ui/select';

	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import {
		Table,
		TableBody,
		TableCell,
		TableHead,
		TableHeader,
		TableRow
	} from '#lib/components/ui/table';
	import { systemApi } from '#lib/api';
	import type { AuditEntry } from '#lib/api/types';
	import { format } from '#lib/format';
	import { onMount } from 'svelte';
	import { ChevronLeft, ChevronRight, RefreshCw } from '@lucide/svelte';

	let entries = $state<AuditEntry[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let offset = $state(0);
	let hasNext = $state(false);
	const limit = 50;

	let result = $state('');
	let action = $state('');
	let actorKind = $state('');
	let detail = $state<AuditEntry | null>(null);

	const resultOptions = [
		{ value: 'all', label: 'all' },
		{ value: 'ok', label: 'ok' },
		{ value: 'denied', label: 'denied' },
		{ value: 'error', label: 'error' }
	];
	const actorOptions = [
		{ value: 'all', label: 'all' },
		{ value: 'web', label: 'web' },
		{ value: 'telegram', label: 'telegram' },
		{ value: 'api_key', label: 'api_key' },
		{ value: 'system', label: 'system' }
	];

	// Guards against a slow earlier request overwriting a newer one: typing in the
	// Action box fires on every keystroke, and responses can arrive out of order.
	let requestSeq = 0;

	async function load() {
		const seq = ++requestSeq;
		loading = true;
		error = null;
		try {
			const response = await systemApi.audit({
				limit,
				offset,
				result: result || undefined,
				action: action || undefined,
				actor_kind: actorKind || undefined
			});
			if (seq !== requestSeq) return; // a newer request superseded this one
			entries = response.items;
			hasNext = response.items.length === limit;
		} catch (failure) {
			if (seq !== requestSeq) return;
			error = failure instanceof Error ? failure.message : 'Could not load the audit log';
			entries = [];
			hasNext = false;
		} finally {
			if (seq === requestSeq) loading = false;
		}
	}

	function applyFilters() {
		offset = 0;
		void load();
	}

	// The Action box filters by substring, so a request per keystroke is waste and
	// makes out-of-order responses likely. Debounce, and still guard in load().
	let actionTimer: ReturnType<typeof setTimeout> | undefined;
	function applyActionFilter() {
		clearTimeout(actionTimer);
		actionTimer = setTimeout(applyFilters, 250);
	}

	$effect(() => () => clearTimeout(actionTimer));

	onMount(load);
</script>

<div class="space-y-3">
	<div class="flex flex-wrap items-end gap-2">
		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Hasil</span>
			<Select
				type="single"
				items={resultOptions}
				value={result || 'all'}
				onValueChange={(next) => {
					result = next === 'all' ? '' : (next ?? '');
					applyFilters();
				}}
			>
				<SelectTrigger size="sm" class="min-w-28">
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{#each resultOptions as option (option.value)}
						<SelectItem value={option.value} label={option.label}>{option.label}</SelectItem>
					{/each}
				</SelectContent>
			</Select>
		</label>

		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Aktor</span>
			<Select
				type="single"
				items={actorOptions}
				value={actorKind || 'all'}
				onValueChange={(next) => {
					actorKind = next === 'all' ? '' : (next ?? '');
					applyFilters();
				}}
			>
				<SelectTrigger size="sm" class="min-w-32">
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{#each actorOptions as option (option.value)}
						<SelectItem value={option.value} label={option.label}>{option.label}</SelectItem>
					{/each}
				</SelectContent>
			</Select>
		</label>

		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Action</span>
			<Input
				class="h-8 w-40"
				placeholder="mis. access.denied"
				bind:value={action}
				oninput={applyActionFilter}
			/>
		</label>

		<Button variant="outline" size="sm" onclick={load} disabled={loading}>
			<RefreshCw class="size-4" />
			Refresh
		</Button>
	</div>

	{#if error}
		<div class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-sm">
			{error}
			<Button variant="link" size="sm" onclick={load}>Try again</Button>
		</div>
	{:else if loading && entries.length === 0}
		<Skeleton class="h-48 w-full rounded-xl" />
	{:else if entries.length === 0}
		<div class="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
			No audit entries match these filters.
		</div>
	{:else}
		<div class="overflow-x-auto rounded-md border">
			<Table>
				<TableHeader>
					<TableRow>
						<TableHead class="whitespace-nowrap text-xs">Time</TableHead>
						<TableHead>Aktor</TableHead>
						<TableHead>Action</TableHead>
						<TableHead>Target</TableHead>
						<TableHead>Hasil</TableHead>
						<TableHead></TableHead>
					</TableRow>
				</TableHeader>
				<TableBody>
					{#each entries as entry (entry.id)}
						<TableRow>
							<TableCell class="whitespace-nowrap text-xs">
								{format.dateTime(entry.at)}
							</TableCell>
							<TableCell class="text-xs">
								{entry.actor_label ?? entry.actor_kind}
							</TableCell>
							<TableCell class="font-mono text-xs">{entry.action}</TableCell>
							<TableCell class="text-xs">
								{entry.target_kind ?? '-'}
								{#if entry.target_id}
									<span class="font-mono">#{entry.target_id}</span>
								{/if}
							</TableCell>
							<TableCell>
								<Badge variant={entry.result === 'ok' ? 'success' : entry.result === 'denied' ? 'warning' : 'destructive'}>
									{entry.result}
								</Badge>
							</TableCell>
							<TableCell>
								<Button variant="ghost" size="sm" onclick={() => (detail = entry)}>Details</Button>
							</TableCell>
						</TableRow>
					{/each}
				</TableBody>
			</Table>
		</div>

		<div class="flex items-center justify-between">
			<Button
				variant="outline"
				size="sm"
				disabled={offset === 0 || loading}
				onclick={() => {
					offset = Math.max(0, offset - limit);
					void load();
				}}
			>
				<ChevronLeft class="size-4" />
				Previous
			</Button>
			<Button
				variant="outline"
				size="sm"
				disabled={!hasNext || loading}
				onclick={() => {
					offset += limit;
					void load();
				}}
			>
				Next
				<ChevronRight class="size-4" />
			</Button>
		</div>
	{/if}
</div>

<svelte:window
	onkeydown={(event) => {
		if (event.key === 'Escape') detail = null;
	}}
/>

{#if detail}
	<div class="fixed inset-0 z-50 flex justify-end bg-black/40">
		<!-- Backdrop: a real button so Escape and keyboard users have an equivalent. -->
		<button
			type="button"
			class="absolute inset-0 cursor-default"
			aria-label="Close audit details"
			onclick={() => (detail = null)}
		></button>
		<div
			class="relative h-full w-full max-w-md overflow-y-auto bg-background p-5 shadow-xl"
			role="dialog"
			aria-modal="true"
			aria-label="Audit details"
			tabindex="-1"
		>
			<div class="flex items-center justify-between">
				<h3 class="text-base font-semibold">Audit details</h3>
				<Button variant="ghost" size="sm" onclick={() => (detail = null)}>Close</Button>
			</div>
			<dl class="mt-4 space-y-2 text-sm">
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Time</dt>
					<dd>{format.dateTime(detail.at)}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Aktor</dt>
					<dd>{detail.actor_kind} · {detail.actor_label ?? '-'}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Action</dt>
					<dd class="font-mono">{detail.action}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Hasil</dt>
					<dd>{detail.result}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">IP</dt>
					<dd class="font-mono text-xs">{detail.ip ?? '-'}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Request ID</dt>
					<dd class="font-mono text-xs">{detail.request_id ?? '-'}</dd>
				</div>
			</dl>
			{#if detail.details}
				<p class="mt-4 text-xs font-medium text-muted-foreground">Details</p>
				<pre class="mt-1 max-h-96 overflow-auto rounded bg-muted p-3 text-[11px]">{JSON.stringify(
						detail.details,
						null,
						2
					)}</pre>
			{/if}
		</div>
	</div>
{/if}
