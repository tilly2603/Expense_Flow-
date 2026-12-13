const API_URL = "";
let allExpenses = [];

// The signed-in account. The server decides who this is and what it may see.
let currentUser = null;
let currentRole = "Employee";

// ---------- Helpers ----------

// Safely display text received from the backend
function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

// Notification (type: success | error | info)
let toastTimer;
function showToast(message, type = "info") {
    const toast = document.getElementById("toast");
    toast.className = "toast " + type;
    toast.textContent = message;
    void toast.offsetWidth;
    toast.classList.add("show");

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
}

// Format amounts in Indian Rupees
function formatCurrency(amount) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2
    }).format(Number(amount) || 0);
}

// Whole rupees for headline figures
function formatRupees(amount) {
    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 0
    }).format(Number(amount) || 0);
}

function formatDate(value) {
    const date = new Date(value + "T00:00:00");
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleDateString("en-IN", {
        day: "numeric", month: "short", year: "numeric"
    });
}

// Count a number up once when it changes
function countUp(element, target, format = v => Math.round(v)) {
    const end = Number(target) || 0;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (reduce || element.dataset.value === String(end)) {
        element.textContent = format(end);
        element.dataset.value = end;
        return;
    }

    const from = Number(element.dataset.value) || 0;
    element.dataset.value = end;
    const start = performance.now();

    function step(now) {
        const t = Math.min((now - start) / 700, 1);
        const eased = 1 - Math.pow(1 - t, 3);
        element.textContent = format(from + (end - from) * eased);
        if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
}

function showSkeleton(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton short"></div>';
}

function emptyState(title, text) {
    return `<div class="empty-state"><strong>${title}</strong><p>${text}</p></div>`;
}

// Send requests to the FastAPI backend
async function apiRequest(endpoint, options = {}) {
    const response = await fetch(API_URL + endpoint, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    let data;

    try {
        data = await response.json();
    } catch {
        data = null;
    }

    // The session ended (or never started): go back to the sign-in screen
    if (response.status === 401 && !options.noRedirect) {
        if (currentUser) showToast("Your session has ended. Please sign in again.", "error");
        showLogin();
        throw new Error("Please sign in");
    }

    if (!response.ok) {
        let message = data?.detail || "Something went wrong.";

        if (Array.isArray(message)) {
            message = message.map(item => item.msg).join(", ");
        }

        throw new Error(message);
    }

    return data;
}

// ---------- Data loading ----------

async function loadExpenses() {
    try {
        allExpenses = await apiRequest("/expenses/");

        renderDashboard();
        renderExpenseTable();
        renderApprovalTable();

    } catch (error) {
        showToast("Could not load expenses. " + error.message, "error");
    }
}

async function loadSummary() {
    try {
        const summary = await apiRequest("/summary");

        countUp(document.getElementById("total-count"), summary.total_expenses);
        countUp(document.getElementById("total-amount"), summary.total_amount, formatCurrency);
        countUp(document.getElementById("pending-count"), summary.pending);
        countUp(document.getElementById("approved-count"), summary.approved);
        countUp(document.getElementById("rejected-count"), summary.rejected);

    } catch (error) {
        showToast("Could not load the summary figures.", "error");
    }
}

async function refreshData() {
    await loadExpenses();
    await loadSummary();
}

// ---------- Overview ----------

const CATEGORY_COLORS = {
    Travel: "#1f4d45",
    Food: "#c9772b",
    Accommodation: "#5b7fa3",
    Equipment: "#7a8f3b",
    Other: "#a8625a"
};

function sumBy(list, keyFn) {
    const totals = {};
    list.forEach(item => {
        const key = keyFn(item);
        totals[key] = (totals[key] || 0) + (Number(item.amount) || 0);
    });
    return totals;
}

// The opening line: how much is waiting on a decision
function renderLede() {
    const pending = allExpenses.filter(e => e.status === "Pending");
    const amount = pending.reduce((sum, e) => sum + (Number(e.amount) || 0), 0);

    const amountEl = document.getElementById("lede-amount");
    const textEl = document.getElementById("lede-text");
    const subEl = document.getElementById("lede-sub");
    const review = document.getElementById("lede-review");

    if (pending.length === 0) {
        amountEl.hidden = true;
        textEl.textContent = allExpenses.length === 0
            ? (currentRole === "Manager" ? "No expenses to review yet." : "You have no expenses yet.")
            : "Nothing is waiting on a decision.";
        subEl.textContent = allExpenses.length === 0
            ? (currentRole === "Manager" ? "Employees' submissions will appear here." : "Add the first expense to start the register.")
            : "Every submitted expense has been approved or rejected.";
        review.hidden = true;
        return;
    }

    amountEl.hidden = false;
    textEl.textContent = currentRole === "Manager"
        ? "is waiting on a decision."
        : "of yours is waiting on a decision.";
    countUp(amountEl, amount, formatRupees);

    const oldest = [...pending].sort((a, b) =>
        a.expense_date.localeCompare(b.expense_date))[0];

    subEl.textContent =
        `${pending.length} ${pending.length === 1 ? "expense" : "expenses"} pending. ` +
        `The oldest is from ${formatDate(oldest.expense_date)}.`;

    // Only managers have an Approvals page to go to
    review.hidden = currentRole !== "Manager";
}

function renderMonthlyChart() {
    const container = document.getElementById("monthly-chart");
    if (!container) return;

    const now = new Date();
    const months = [];

    for (let i = 5; i >= 0; i--) {
        const date = new Date(now.getFullYear(), now.getMonth() - i, 1);
        months.push({
            year: date.getFullYear(),
            month: date.getMonth(),
            label: date.toLocaleDateString("en-IN", { month: "short" }),
            total: 0,
            current: i === 0
        });
    }

    allExpenses.forEach(expense => {
        const d = new Date(expense.expense_date + "T00:00:00");
        if (Number.isNaN(d.getTime())) return;

        const match = months.find(m =>
            m.year === d.getFullYear() && m.month === d.getMonth());
        if (match) match.total += Number(expense.amount) || 0;
    });

    const highest = Math.max(...months.map(m => m.total), 1);

    container.innerHTML = months.map(m => `
        <div class="chart-column ${m.total === 0 ? "empty" : ""} ${m.current ? "now" : ""}"
             title="${escapeHTML(m.label)} ${m.year}: ${formatCurrency(m.total)}">
            <span class="chart-value">${m.total === 0 ? "" : formatRupees(m.total)}</span>
            <div class="chart-bar" style="height:0" data-height="${m.total === 0 ? 0 : Math.max((m.total / highest) * 82, 3)}"></div>
        </div>
    `).join("");

    let labels = document.getElementById("monthly-months");
    if (!labels) {
        labels = document.createElement("div");
        labels.id = "monthly-months";
        labels.className = "chart-months";
        container.after(labels);
    }
    labels.innerHTML = months.map(m => `<span>${escapeHTML(m.label)}</span>`).join("");

    requestAnimationFrame(() => requestAnimationFrame(() => {
        container.querySelectorAll(".chart-bar").forEach((bar, i) => {
            bar.style.transitionDelay = (i * 60) + "ms";
            bar.style.height = bar.dataset.height + "%";
        });
    }));
}

function renderCategoryChart() {
    const container = document.getElementById("category-chart");
    if (!container) return;

    const totals = sumBy(allExpenses, e => e.category);
    const entries = Object.entries(totals).sort((a, b) => b[1] - a[1]);
    const grand = entries.reduce((sum, [, v]) => sum + v, 0);

    if (grand === 0) {
        container.innerHTML = emptyState(
            "No spending yet",
            "Categories appear here once an expense is submitted."
        );
        return;
    }

    container.innerHTML = `
        <div class="stack">
            ${entries.map(([name, value]) => `
                <span style="background:${CATEGORY_COLORS[name] || "#888"}"
                      data-width="${(value / grand) * 100}"
                      title="${escapeHTML(name)}: ${formatCurrency(value)}"></span>
            `).join("")}
        </div>
        <ul class="cat-list">
            ${entries.map(([name, value]) => `
                <li>
                    <span class="sw" style="background:${CATEGORY_COLORS[name] || "#888"}"></span>
                    <span>${escapeHTML(name)}</span>
                    <span class="amt">${formatRupees(value)}</span>
                    <span class="pct">${Math.round((value / grand) * 100)}%</span>
                </li>
            `).join("")}
        </ul>`;

    requestAnimationFrame(() => requestAnimationFrame(() => {
        container.querySelectorAll(".stack span").forEach((seg, i) => {
            seg.style.transitionDelay = (i * 80) + "ms";
            seg.style.width = `calc(${seg.dataset.width}% - 2px)`;
        });
    }));
}

function statusPill(status) {
    return `<span class="status ${escapeHTML(status)}">${escapeHTML(status)}</span>`;
}

function renderDashboard() {
    renderLede();
    renderMonthlyChart();
    renderCategoryChart();

    const recent = [...allExpenses].sort((a, b) => b.id - a.id).slice(0, 5);
    const container = document.getElementById("recent-expenses");

    if (recent.length === 0) {
        container.innerHTML = emptyState(
            "No expenses yet",
            currentRole === "Manager" ? "Employees' submissions will appear here." : "Use New expense to add the first one."
        );
        return;
    }

    container.innerHTML = `
        <div class="table-wrapper">
            <table>
                <thead>
                    <tr>
                        <th>Expense</th>
                        <th>Category</th>
                        <th>Date</th>
                        <th>Status</th>
                        <th class="num">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    ${recent.map(expense => `
                        <tr>
                            <td>
                                <strong>${escapeHTML(expense.title)}</strong>
                                <span class="sub">${escapeHTML(expense.employee_name)}</span>
                            </td>
                            <td>${escapeHTML(expense.category)}</td>
                            <td>${escapeHTML(formatDate(expense.expense_date))}</td>
                            <td>${statusPill(expense.status)}</td>
                            <td class="num">${formatCurrency(expense.amount)}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>`;
}

// ---------- Register ----------

function renderExpenseTable() {
    const container = document.getElementById("expense-table");
    const searchInput = document.getElementById("search-input");
    const statusFilter = document.getElementById("status-filter");

    if (!container || !searchInput || !statusFilter) return;

    const search = searchInput.value.toLowerCase().trim();
    const filter = statusFilter.value;

    const filtered = allExpenses.filter(expense => {
        const matchesSearch = [
            expense.employee_name,
            expense.title,
            expense.category
        ].some(value => String(value).toLowerCase().includes(search));

        return matchesSearch && (filter === "All" || expense.status === filter);
    });

    if (filtered.length === 0) {
        container.innerHTML = allExpenses.length === 0
            ? emptyState(
                currentRole === "Manager" ? "The register is empty" : "You have not submitted anything",
                currentRole === "Manager" ? "Submitted expenses will be listed here." : "Use New expense to add your first one.")
            : emptyState("No matches", "Try a different search or choose All statuses.");
        return;
    }

    container.innerHTML = `
        <div class="table-wrapper">
            <table>
                <thead>
                    <tr>
                        <th>Id</th>
                        <th>Expense</th>
                        <th>Category</th>
                        <th>Date</th>
                        <th>Status</th>
                        <th class="num">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    ${filtered.map(expense => `
                        <tr>
                            <td>#${expense.id}</td>
                            <td>
                                <strong>${escapeHTML(expense.title)}</strong>
                                <span class="sub">${escapeHTML(expense.employee_name)}</span>
                            </td>
                            <td>${escapeHTML(expense.category)}</td>
                            <td>${escapeHTML(formatDate(expense.expense_date))}</td>
                            <td>${statusPill(expense.status)}</td>
                            <td class="num">${formatCurrency(expense.amount)}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>`;
}

// ---------- Approvals ----------

function renderApprovalTable() {
    const container = document.getElementById("approval-table");
    const note = document.getElementById("approvals-note");

    const pendingExpenses = allExpenses.filter(e => e.status === "Pending");

    // Count of waiting expenses beside the Approvals tab
    const badge = document.getElementById("pending-badge");
    badge.textContent = pendingExpenses.length;
    badge.hidden = pendingExpenses.length === 0;

    note.textContent = "Expenses waiting for a decision. Each one can be decided once.";

    if (pendingExpenses.length === 0) {
        container.innerHTML = emptyState(
            "Nothing to review",
            "Every submitted expense has been decided."
        );
        return;
    }

    container.innerHTML = `
        <div class="table-wrapper">
            <table>
                <thead>
                    <tr>
                        <th>Expense</th>
                        <th>Category</th>
                        <th>Date</th>
                        <th class="num">Amount</th>
                        <th>Decision</th>
                    </tr>
                </thead>
                <tbody>
                    ${pendingExpenses.map(expense => `
                        <tr>
                            <td>
                                <strong>${escapeHTML(expense.title)}</strong>
                                <span class="sub">${escapeHTML(expense.employee_name)}</span>
                            </td>
                            <td>${escapeHTML(expense.category)}</td>
                            <td>${escapeHTML(formatDate(expense.expense_date))}</td>
                            <td class="num">${formatCurrency(expense.amount)}</td>
                            <td style="padding-left:16px">
                                <button class="action-btn approve-btn"
                                           onclick="updateStatus(${expense.id}, 'Approved')">Approve</button>
                                       <button class="action-btn reject-btn"
                                           onclick="updateStatus(${expense.id}, 'Rejected')">Reject</button>
                            </td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>`;
}

// ---------- Actions ----------

document.getElementById("expense-form")
    .addEventListener("submit", async function(event) {

        event.preventDefault();

        if (!this.checkValidity()) {
            this.reportValidity();
            return;
        }

        const button = document.getElementById("submit-btn");

        const expense = {
            title: document.getElementById("title").value.trim(),
            category: document.getElementById("category").value,
            amount: Number(document.getElementById("amount").value),
            expense_date: document.getElementById("expense_date").value,
            description: document.getElementById("description").value.trim()
        };

        button.disabled = true;
        button.textContent = "Submitting";

        try {
            await apiRequest("/expenses/", {
                method: "POST",
                body: JSON.stringify(expense)
            });

            showToast("Expense submitted. It is now pending.", "success");

            this.reset();
            document.getElementById("expense_date").value =
                new Date().toLocaleDateString("en-CA");

            await refreshData();
            showPage("expenses");

        } catch (error) {
            showToast(error.message, "error");

        } finally {
            button.disabled = false;
            button.textContent = "Submit expense";
        }
    });

async function updateStatus(expenseId, status) {
    const confirmed = confirm(
        `${status === "Approved" ? "Approve" : "Reject"} this expense?`
    );

    if (!confirmed) return;

    try {
        await apiRequest(`/expenses/${expenseId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status: status })
        });

        showToast(status === "Approved" ? "Expense approved." : "Expense rejected.", "success");

        await refreshData();

    } catch (error) {
        showToast(error.message, "error");
    }
}

// ---------- Navigation ----------

function showPage(pageName) {
    const selectedPage = document.getElementById(pageName + "-page");
    if (!selectedPage) return;

    // Employees have no Approvals page
    if (pageName === "approvals" && currentRole !== "Manager") return;
    if (pageName === "submit" && currentRole === "Manager") return;

    document.querySelectorAll(".page").forEach(page => {
        page.classList.remove("active-page");
    });
    selectedPage.classList.add("active-page");

    document.querySelectorAll(".nav-link").forEach(button => {
        button.classList.toggle("active", button.dataset.page === pageName);
    });

    const titles = {
        dashboard: "Overview",
        submit: "New expense",
        expenses: "Register",
        approvals: "Approvals"
    };
    document.title = titles[pageName] + " | ExpenseFlow";

    if (pageName === "expenses") renderExpenseTable();
    if (pageName === "approvals") renderApprovalTable();

    window.scrollTo({ top: 0 });
}

document.querySelectorAll(".nav-link").forEach(button => {
    button.addEventListener("click", () => showPage(button.dataset.page));
});

document.getElementById("search-input")
    .addEventListener("input", renderExpenseTable);

document.getElementById("status-filter")
    .addEventListener("change", renderExpenseTable);

// ---------- Sign in and out ----------

function showLogin() {
    currentUser = null;
    allExpenses = [];

    document.getElementById("app").hidden = true;
    document.getElementById("login-view").hidden = false;
    document.getElementById("login-password").value = "";
    document.title = "Sign in | ExpenseFlow";
}

function showApp(user) {
    currentUser = user;
    currentRole = user.role;
    const isManager = user.role === "Manager";

    document.getElementById("login-view").hidden = true;
    document.getElementById("app").hidden = false;

    document.getElementById("account-name").textContent = user.full_name;
    document.getElementById("account-role").textContent = user.role;
    document.getElementById("submit-as").textContent = user.full_name;

    // Only managers have an Approvals page; only employees submit expenses
    document.getElementById("nav-approvals").hidden = !isManager;
    document.getElementById("nav-submit").hidden = isManager;
    document.getElementById("lede-new").hidden = isManager;

    document.getElementById("register-note").textContent = isManager
        ? "Every expense that has been submitted."
        : "The expenses you have submitted.";

    ["recent-expenses", "expense-table", "approval-table"].forEach(showSkeleton);

    showPage("dashboard");
    refreshData();
}

// Sign in and create-account share one form
let loginMode = "login";

function setLoginMode(mode) {
    loginMode = mode;
    const registering = mode === "register";

    document.getElementById("login-heading").textContent =
        registering ? "Create account" : "Sign in";
    document.getElementById("login-lede").textContent = registering
        ? "Accounts are for employees. Once you are in, you can submit expenses and follow their status."
        : "Employees submit expenses and follow their status. Managers review everything that is waiting.";

    document.getElementById("register-name-field").hidden = !registering;
    document.getElementById("password-hint").hidden = !registering;
    document.getElementById("demo-accounts").hidden = registering;
    document.getElementById("login-btn").textContent =
        registering ? "Create account" : "Sign in";
    document.getElementById("switch-text").textContent =
        registering ? "Already have an account?" : "New here?";
    document.getElementById("switch-mode").textContent =
        registering ? "Sign in" : "Create an account";
    document.getElementById("login-password").autocomplete =
        registering ? "new-password" : "current-password";
    document.getElementById("login-error").hidden = true;
}

document.getElementById("switch-mode").addEventListener("click", () => {
    setLoginMode(loginMode === "login" ? "register" : "login");
});

document.getElementById("login-form").addEventListener("submit", async event => {
    event.preventDefault();

    const registering = loginMode === "register";
    const button = document.getElementById("login-btn");
    const error = document.getElementById("login-error");
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    const fullName = document.getElementById("register-name").value.trim();

    const fail = message => {
        error.textContent = message;
        error.hidden = false;
    };

    error.hidden = true;

    if (!username || !password) {
        return fail("Enter your username and password.");
    }

    if (registering) {
        if (fullName.length < 2) return fail("Enter your full name.");
        if (!/^[A-Za-z0-9_.]{3,30}$/.test(username)) {
            return fail("Username: 3 to 30 letters, numbers, dots or underscores.");
        }
        if (password.length < 8 || !/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
            return fail("Password needs 8 or more characters, with a letter and a number.");
        }
    }

    button.disabled = true;
    button.textContent = registering ? "Creating account" : "Signing in";

    try {
        const user = await apiRequest(registering ? "/auth/register" : "/auth/login", {
            method: "POST",
            body: JSON.stringify(registering
                ? { full_name: fullName, username, password }
                : { username, password }),
            noRedirect: true
        });

        document.getElementById("login-form").reset();
        setLoginMode("login");
        showApp(user);

        if (registering) showToast("Account created. Welcome, " + user.full_name + ".", "success");

    } catch (err) {
        fail(err.message);
        document.getElementById("login-password").value = "";
        document.getElementById("login-password").focus();

    } finally {
        button.disabled = false;
        button.textContent = loginMode === "register" ? "Create account" : "Sign in";
    }
});

document.getElementById("logout-btn").addEventListener("click", async () => {
    try {
        await apiRequest("/auth/logout", { method: "POST", noRedirect: true });
    } catch {}

    currentUser = null;
    showLogin();
});

// ---------- Start ----------

document.addEventListener("DOMContentLoaded", async () => {
    document.getElementById("expense_date").value =
        new Date().toLocaleDateString("en-CA");

    // Already signed in (the cookie is still valid)?
    try {
        const user = await apiRequest("/auth/me", { noRedirect: true });
        showApp(user);
    } catch {
        showLogin();
    }
});