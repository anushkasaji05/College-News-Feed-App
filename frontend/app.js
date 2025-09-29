// --- app.js ---

const API_BASE = "http://127.0.0.1:8000/api/posts";

let offset = 0;
const limit = 10;

// NEW: toggle Developer mode by toggling a class on <body>
// dev mode: toggle + persistence
function toggleDeveloperMode(isOn) {
  document.body.classList.toggle("dev-off", !isOn);
  try { localStorage.setItem("devMode", isOn ? "on" : "off"); } catch {}
}

// set initial state from localStorage
document.addEventListener("DOMContentLoaded", () => {
  const cb = document.getElementById("devToggle");
  const saved = (localStorage.getItem("devMode") === "on");
  if (cb) cb.checked = saved;
  toggleDeveloperMode(saved);
});


// --- Helper function to fetch JSON ---
async function fetchJSON(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`HTTP error! Status: ${res.status}`);
  return res.json();
}

// --- Load posts with pagination ---
async function loadPosts() {
  try {
    const posts = await fetchJSON(`${API_BASE}?limit=${limit}&offset=${offset}`);
    renderPosts(posts.posts);
    offset += limit;
  } catch (err) {
    console.error("Error loading posts:", err);
  }
}

// --- Load top scoring posts ---
async function loadHot() {
  try {
    const posts = await fetchJSON(`${API_BASE}/hot?limit=10`);
    renderPosts(posts.posts, true);
  } catch (err) {
    console.error("Error loading hot posts:", err);
  }
}

// --- Load lowest scoring posts ---
async function loadCold() {
  try {
    const posts = await fetchJSON(`${API_BASE}/cold?limit=10`);
    renderPosts(posts.posts, true);
  } catch (err) {
    console.error("Error loading cold posts:", err);
  }
}

// --- Load comments for a post and render them ---
async function loadComments(postId, container, btnInSameRow) {
  try {
    const data = await fetchJSON(`${API_BASE}/${postId}/comments`);
    const comments = data.comments || [];

    // Build a UL of comments
    const ul = document.createElement("ul");
    if (comments.length === 0) {
      const li = document.createElement("li");
      li.textContent = "No comments yet.";
      ul.appendChild(li);
    } else {
      comments.forEach(c => {
        const li = document.createElement("li");
        li.innerHTML = `<b>${c.author_id ?? "Anon"}:</b> ${c.content}`;
        ul.appendChild(li);
      });
    }

    // Render into container
    container.innerHTML = "";
    container.appendChild(ul);

    // Sync the visible counter
    const row = btnInSameRow
      ? btnInSameRow.closest("tr")
      : container.closest("tr")?.previousElementSibling; // comments row -> main row
    const countEl = row?.querySelector(".comment-count");
    if (countEl) countEl.textContent = comments.length;
  } catch (err) {
    console.error("Error loading comments:", err);
  }
}

// --- Add a comment to a post (optimistic update + counter bump) ---
async function addComment(postId, input, container) {
  const content = (input.value || "").trim();
  if (!content) return;

  try {
    const res = await fetchJSON(`${API_BASE}/comment`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ post_id: postId, content })
    });

    // Clear input
    input.value = "";

    // Optimistically add to the DOM (shows instantly)
    if (container) {
      const li = document.createElement("li");
      li.textContent = res?.content || content;
      let ul = container.querySelector("ul");
      if (!ul) {
        ul = document.createElement("ul");
        container.appendChild(ul);
      }
      ul.prepend(li);
    }

    // Increment the visible counter in the same row
    const row = input.closest("tr");
    const countEl = row?.querySelector(".comment-count");
    if (countEl) {
      const n = parseInt(countEl.textContent || "0", 10) || 0;
      countEl.textContent = n + 1;
    }
  } catch (err) {
    console.error("Error adding comment:", err);
  }
}

// --- Like a post (update count only, keep button) ---
async function likePost(postId, btn) {
  try {
    const res = await fetchJSON(`${API_BASE}/like`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ post_id: postId })
    });
    const tr = btn.closest("tr");
    const cnt = tr.querySelector(".like-count");
    if (cnt) cnt.textContent = res.like_count;
  } catch (err) {
    console.error("Error liking post:", err);
  }
}

// --- Render posts into the table (with a hidden comments row per post) ---
function renderPosts(posts, reset = false) {
  const body = document.getElementById("postsBody");
  if (reset) {
    offset = 0;
    body.innerHTML = "";
  }

  posts.forEach(post => {
    // main row
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="dev-only">${post.id}</td>
      <td class="dev-only">${Number(post.score).toFixed(2)}</td>
      <td>${post.content}</td>
      <td>
        <span class="like-count">${post.like_count || 0}</span>
        <button type="button" onclick="likePost('${post.id}', this)">Like</button>
      </td>
      <td>
        <button type="button" onclick="toggleComments('${post.id}', this)">View</button>
        <span class="comment-count">${post.comment_count ?? 0}</span>
      </td>
      <td class="comment-box">
        <input type="text" class="comment-input" placeholder="Write a comment..." />
        <button type="button" onclick="submitComment('${post.id}', this)">Submit</button>
      </td>
    `;

    // comments row (hidden by default)
    const trComments = document.createElement("tr");
    trComments.className = "comments-row";
    trComments.innerHTML = `
      <td colspan="6">
        <div id="comments-${post.id}" style="display:none"></div>
      </td>
    `;

    body.appendChild(tr);
    body.appendChild(trComments);
  });
}

// --- Show/hide comments ---
function toggleComments(postId, btn) {
  const container = document.getElementById(`comments-${postId}`);
  if (!container) return;

  if (container.style.display === "block") {
    container.style.display = "none";
    container.innerHTML = "";
  } else {
    container.style.display = "block";
    loadComments(postId, container, btn); // also syncs the counter
  }
}

// --- Submit comment from input ---
function submitComment(postId, btn) {
  const tr = btn.closest("tr");
  const input = tr.querySelector(".comment-input");
  const container = document.getElementById(`comments-${postId}`);
  addComment(postId, input, container);
}

// --- Load initial posts ---
loadPosts();
