<template>
  <div class="app-shell">
    <nav class="nav-bar" aria-label="Primary navigation">
      <RouterLink class="brand" to="/">Shopperboy</RouterLink>
      <div class="nav-links">
        <RouterLink to="/">Dashboard</RouterLink>
        <RouterLink to="/money">Money</RouterLink>
        <RouterLink to="/shopping">Shopping</RouterLink>
        <RouterLink to="/recipes">Recipes</RouterLink>
        <RouterLink to="/media">Media</RouterLink>
        <RouterLink to="/ratings">Ratings</RouterLink>
        <RouterLink to="/analysis">Analysis</RouterLink>
        <RouterLink to="/settings">Settings</RouterLink>
      </div>
    </nav>
    <main>
      <RouterView />
    </main>
  </div>
</template>
