<script lang="ts" generics="T">
	import type { Snippet } from 'svelte';
	import PageControls from '#lib/components/page-controls.svelte';
	import { defaultPageSize, pageCount } from '#lib/pagination';

	let { items, loading = false, children }: {
		items: T[];
		loading?: boolean;
		children: Snippet<[T[]]>;
	} = $props();

	let selectedPage = $state(1);
	let pageSize = $state(defaultPageSize);
	const lastPage = $derived(pageCount(items.length, pageSize));
	const page = $derived(Math.min(selectedPage, lastPage));

	$effect(() => {
		if (selectedPage > lastPage) selectedPage = lastPage;
	});
</script>

<div class="space-y-3">
	{@render children(items.slice((page - 1) * pageSize, page * pageSize))}
	{#if !loading && items.length > defaultPageSize}
		<PageControls
			total={items.length}
			{page}
			{pageSize}
			onPageChange={(next) => (selectedPage = next)}
			onPageSizeChange={(next) => { pageSize = next; selectedPage = 1; }}
		/>
	{/if}
</div>
