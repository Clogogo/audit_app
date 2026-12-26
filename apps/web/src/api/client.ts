import axios, { type AxiosResponse } from 'axios';
import type {
  Discount, Family, FamilyIn, FamilyTerm,
  User,
  AppSettings,
  UserAdminUpdate,
  Role,
  RoleIn,
  Permission,
  Transaction,
  TransactionCreate,
  TransactionSummary,
  TransactionAISummary,
  PaginatedTransactions,
  BankStatement,
  BankTransaction,
  BankAccount,
  BankAccountCreate,
  ReconciliationStatus,
  AuditLogEntry, SystemLogEntry, SystemLogLevel, LibraryBook, LibraryBookInput, BookLoan, LibraryTeacher,
  StatementImportItem,
  StatementImportResult,
  ValidationReport,
  LLMStatementParseResult,
  LLMStatementUploadResult,
  LLMStatementImportRequest,
  LLMStatementImportResult,
  BankAccountReportSummary,
  BankAccountReport,
  TaxSummary,
  ComputedFinancialStatements,
  Asset,
  AssetCreate,
  AssetsSummary,
  Term,
  TermCreate,
  StaffMember,
  StaffMemberIn,
  Class,
  ClassIn,
  ClassUpdate,
  PaymentTypeOut,
  PaymentTypeIn,
  PaymentTypeUpdate,
  Charge,
  ChargeIn,
  Teacher,
  Student,
  StudentIn,
  Enrollment,
  EnrollmentIn,
  EnrollmentForTerm,
  StudentPayment,
  StudentStatement,
  TransactionSplitIn,
  RecordPaymentIn,
  StaffLoan,
  StaffLoanIn,
  LoanPayment,
  LoanPaymentIn,
  MatchedTransaction,
  PayrollLine,
  PayrollLineIn,
  PayrollEntryOut,
  PayrollReconcileResult,
  ChartResponse,
  ChartImportResult,
  MappingsResponse,
  ProfitAndLoss,
  TrialBalance,
  Ledger,
  PayrollScheduleLineIn,
  NextPayrollMonth,
  SchoolLoan,
  SchoolLoanIn,
  SchoolLoanPaymentOut,
  SchoolLoanPaymentIn,
  AdvancePayment,
  AdvancePaymentIn,
  InventoryItem,
  InventoryItemIn,
  StockRequest,
  StockRequestIn,
  StockMovement,
  StockAdjustmentIn,
  SalesSummary,
  ItemReport,
  SchoolProfile,
  SchoolProfileIn,
  BonusType,
  BonusTypeIn,
  TeacherBonus,
  TeacherBonusIn,
  FinancialReport,
} from './types';
import { activeSchoolId } from '../lib/activeSchool';

// In production VITE_API_URL points to the Render backend (e.g. https://financeaudit-api.onrender.com)
// In development the Vite proxy rewrites /api → localhost:8000
const baseURL = import.meta.env.VITE_API_URL
  ? `${import.meta.env.VITE_API_URL}`
  : '/api';

const api = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
});

// Add Authorization header to all requests if token exists
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (!config.url?.startsWith('/schools/mine')) {
    const schoolId = activeSchoolId();
    if (schoolId) config.headers['X-School-ID'] = schoolId;
  }
  return config;
});

const unwrap = <T>(r: AxiosResponse<T>) => r.data;

// Transactions
export const getTransactions = (params?: {
  type?: string;
  category?: string;
  bank?: string;
  vendor?: string;
  start_date?: string;
  end_date?: string;
  limit?: number;
  offset?: number;
}) => api.get<PaginatedTransactions>('/transactions', { params }).then(unwrap);

export const getTransactionYears = () =>
  api.get<number[]>('/transactions/years').then(unwrap);

export const getSummary = (params?: {
  start_date?: string;
  end_date?: string;
  bank?: string;
  vendor?: string;
}) => api.get<TransactionSummary>('/transactions/summary', { params }).then(unwrap);

export const getAISummary = (params?: {
  start_date?: string;
  end_date?: string;
  bank?: string;
  vendor?: string;
  term_id?: number;
}) => api.get<TransactionAISummary>('/transactions/ai-summary', { params }).then(unwrap);

export const createTransaction = (body: TransactionCreate) =>
  api.post<Transaction>('/transactions', body).then(unwrap);

export const updateTransaction = (id: number, body: Partial<TransactionCreate>) =>
  api.put<Transaction>(`/transactions/${id}`, body).then(unwrap);

export const replaceTransactionSplits = (id: number, lines: TransactionSplitIn[]) =>
  api.put<Transaction>(`/transactions/${id}/splits`, { lines }).then(unwrap);

export const removeTransactionSplits = (id: number) =>
  api.delete<Transaction>(`/transactions/${id}/splits`).then(unwrap);

export const deleteTransaction = (id: number) =>
  api.delete<{ ok: boolean }>(`/transactions/${id}`).then(unwrap);

export const batchUpdateCategory = (ids: number[], category: string) =>
  api.patch<{ updated: number }>('/transactions/batch-category', { ids, category }).then(unwrap);

// Bank Statements
export const uploadBankStatement = (file: File, bankName: string, accountHolderName?: string) => {
  const form = new FormData();
  form.append('file', file);
  form.append('bank_name', bankName);
  if (accountHolderName) {
    form.append('account_holder_name', accountHolderName);
  }
  return api
    .post<BankStatement>('/bank-statements', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

export const getBankStatements = () =>
  api.get<BankStatement[]>('/bank-statements').then(unwrap);

export const deleteBankStatement = (stmtId: number) =>
  api.delete(`/bank-statements/${stmtId}`);

export const batchDeleteBankStatements = (ids: number[]) =>
  api.post<{ deleted: number }>('/bank-statements/batch-delete', { ids }).then(unwrap);

export const getBankTransactions = (statementId: number) =>
  api.get<BankTransaction[]>(`/bank-statements/${statementId}/transactions`).then(unwrap);

export const importStatementTransactions = (
  stmtId: number,
  items: StatementImportItem[],
  bankAccountId?: number,
  resolutionMode: 'manual' | 'auto' = 'manual',
) =>
  api.post<StatementImportResult>(`/bank-statements/${stmtId}/import-transactions`, {
    items,
    bank_account_id: bankAccountId ?? null,
    resolution_mode: resolutionMode,
  }).then(unwrap);

export const validateBankStatement = (stmtId: number) =>
  api.get<ValidationReport>(`/bank-statements/${stmtId}/validate`).then(unwrap);

export const autoMatch = (statementId: number) =>
  api.post<{ matched: number }>(`/reconcile/${statementId}/auto-match`).then(unwrap);

export const manualMatch = (bankTxId: number, transactionId: number) =>
  api
    .post<{ ok: boolean }>('/reconcile/manual-match', {
      bank_transaction_id: bankTxId,
      transaction_id: transactionId,
    })
    .then(unwrap);

export const unmatch = (bankTxId: number) =>
  api.delete<{ ok: boolean }>(`/reconcile/match/${bankTxId}`).then(unwrap);

export const getReconciliationStatus = (statementId: number) =>
  api.get<ReconciliationStatus>(`/reconcile/${statementId}/status`).then(unwrap);

export const exportReconciliation = (statementId: number, format: 'csv' | 'pdf') =>
  api
    .get<Blob>(`/reconcile/${statementId}/export`, {
      params: { format },
      responseType: 'blob',
    })
    .then(unwrap);

// Duplicate Detection
export const scanDuplicates = () =>
  api.post<{ scanned: number; flagged: number }>('/duplicates/scan').then(unwrap);

export const getPendingDuplicates = () =>
  api.get<Transaction[]>('/duplicates/pending').then(unwrap);

export const keepTransaction = (txId: number, duplicateId?: number) =>
  api.post<{ ok: boolean; kept_id: number }>(`/duplicates/${txId}/keep`, null, { params: { duplicate_id: duplicateId } }).then(unwrap);

export const markNotDuplicate = (txId: number) =>
  api.post<{ ok: boolean }>(`/duplicates/${txId}/mark-not-duplicate`).then(unwrap);

export const getDuplicateStats = () =>
  api.get<{ total_duplicates: number; pending: number; reviewed: number }>('/duplicates/stats').then(unwrap);

// Bank Accounts
export const getBankAccounts = () =>
  api.get<BankAccount[]>('/bank-accounts').then(unwrap);

export const createBankAccount = (body: BankAccountCreate) =>
  api.post<BankAccount>('/bank-accounts', body).then(unwrap);

export const updateBankAccount = (id: number, body: BankAccountCreate) =>
  api.put<BankAccount>(`/bank-accounts/${id}`, body).then(unwrap);

export const deleteBankAccount = (id: number) =>
  api.delete<void>(`/bank-accounts/${id}`).then(unwrap);

export const updateBankAccountBalance = (id: number, balance: number | null) =>
  api.patch<BankAccount>(`/bank-accounts/${id}/balance`, { current_balance: balance }).then(unwrap);

// Terms — named custom date ranges, reusable as a filter across pages
export const getTerms = () =>
  api.get<Term[]>('/terms/').then(unwrap);

export const createTerm = (body: TermCreate) =>
  api.post<Term>('/terms/', body).then(unwrap);

export const updateTerm = (id: number, body: TermCreate) =>
  api.put<Term>(`/terms/${id}`, body).then(unwrap);

export const deleteTerm = (id: number) =>
  api.delete<void>(`/terms/${id}`).then(unwrap);

export const updateBankAccountOpeningBalance = (
  id: number,
  opening_balance: number | null,
  opening_balance_date?: string | null,
) =>
  api.patch<BankAccount>(`/bank-accounts/${id}/opening-balance`, { opening_balance, opening_balance_date }).then(unwrap);

export const getAccountTransactions = (accountId: number) =>
  api.get<Transaction[]>(`/bank-accounts/${accountId}/transactions`).then(unwrap);

export const linkTransaction = (accountId: number, txId: number) =>
  api.patch<{ ok: boolean }>(`/bank-accounts/${accountId}/transactions/${txId}`).then(unwrap);

export const unlinkTransaction = (accountId: number, txId: number) =>
  api.delete<{ ok: boolean }>(`/bank-accounts/${accountId}/transactions/${txId}`).then(unwrap);

// Reports
export const exportReport = (
  format: 'csv' | 'pdf',
  params?: { start_date?: string; end_date?: string },
) =>
  api
    .get<Blob>('/reports/export', { params: { format, ...params }, responseType: 'blob' })
    .then(unwrap);

export const exportAuditReport = (params: {
  start_date?: string;
  end_date?: string;
  opinion?: 'unqualified' | 'qualified';
  qualification_note?: string;
}) =>
  api
    .get<Blob>('/reports/audit-report', { params, responseType: 'blob' })
    .then(unwrap);

// Audit Log
export const getAuditLog = (params?: {
  entity_type?: string;
  entity_id?: number;
  limit?: number;
}) => api.get<AuditLogEntry[]>('/audit-log', { params }).then(unwrap);

// Library
export const getLibraryBooks = () => api.get<LibraryBook[]>('/library/books').then(unwrap);
export const saveLibraryBook = (data: LibraryBookInput, id?: number) =>
  (id ? api.put<LibraryBook>(`/library/books/${id}`, data) : api.post<LibraryBook>('/library/books', data)).then(unwrap);
export const deleteLibraryBook = (id: number) => api.delete(`/library/books/${id}`).then(unwrap);
export const getBookLoans = () => api.get<BookLoan[]>('/library/loans').then(unwrap);
export const issueBook = (data: { book_id: number; staff_id: number; quantity: number }) =>
  api.post<BookLoan>('/library/loans', data).then(unwrap);
export const returnBook = (loanId: number) => api.post<BookLoan>(`/library/loans/${loanId}/return`).then(unwrap);
export const getLibraryClasses = () => api.get<string[]>('/library/classes').then(unwrap);
export const getLibraryTeachers = () => api.get<LibraryTeacher[]>('/library/teachers').then(unwrap);

// System Log
export const getSystemLog = (params?: { level?: SystemLogLevel; before_id?: number }) =>
  api.get<SystemLogEntry[]>('/system-log', { params }).then(unwrap);

// Health / AI status
export interface HealthStatus {
  status: string;
  ai: {
    provider: string;
    model: string;
    configured: boolean;
    ollama_available: boolean;
  };
}
export const getHealth = () => api.get<HealthStatus>('/health').then(unwrap);
// ── LLM Bank Statement Parsing ────────────────────────────────────────────────

export const parseBankStatementLLM = (file: File) => {
  const form = new FormData();
  form.append('file', file);
  return api
    .post<LLMStatementParseResult>('/bank-statements-llm/parse', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

export const uploadBankStatementLLM = (file: File, bankAccountId?: number) => {
  const form = new FormData();
  form.append('file', file);
  if (bankAccountId) {
    form.append('bank_account_id', bankAccountId.toString());
  }
  return api
    .post<LLMStatementUploadResult>('/bank-statements-llm/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

export const getLLMStatementTransactions = (statementId: number) =>
  api.get<BankTransaction[]>(`/bank-statements-llm/${statementId}/transactions`).then(unwrap);

export const importLLMStatementTransactions = (
  stmtId: number,
  items: LLMStatementImportRequest['items'],
  bankAccountId?: number,
) =>
  api.post<LLMStatementImportResult>(`/bank-statements-llm/${stmtId}/import`, {
    statement_id: stmtId,
    items,
    bank_account_id: bankAccountId ?? null,
  }).then(unwrap);

export const deleteLLMStatement = (stmtId: number) =>
  api.delete(`/bank-statements-llm/${stmtId}`);

// ── Bank Account Reports ──────────────────────────────────────────────────────

export const getBankAccountReports = (params?: { start_date?: string; end_date?: string }) =>
  api.get<BankAccountReportSummary[]>('/bank-statements/bank-accounts', { params }).then(unwrap);

export const getBankAccountReport = (
  accountId: number,
  params?: { start_date?: string; end_date?: string }
) =>
  api.get<BankAccountReport>(`/bank-statements/bank-accounts/${accountId}`, { params }).then(unwrap);

// ── Authentication ────────────────────────────────────────────────────────────

// ── Tax (Nigeria CIT) ─────────────────────────────────────────────────────────

export const getTaxSummary = (params: {
  year?: number;
  start_date?: string;
  end_date?: string;
}) => api.get<TaxSummary>('/tax/summary', { params }).then(unwrap);

export const getTaxYears = () =>
  api.get<number[]>('/tax/years').then(unwrap);

export const exportCITExcel = (params: {
  year?: number;
  start_date?: string;
  end_date?: string;
  share_capital?: number;
  retained_earnings_bf?: number;
  short_term_debt?: number;
  other_reserves?: number;
}) =>
  api
    .get<Blob>('/tax/export', { params, responseType: 'blob' })
    .then(unwrap);

// ── Financial Statements ─────────────────────────────────────────────────────

export const getComputedFinancialStatements = (params: {
  start_date: string;
  end_date: string;
  company?: string;
}) => api.get<ComputedFinancialStatements>('/financial-statements/computed', { params }).then(unwrap);

export const downloadFinancialStatements = () =>
  api.get<Blob>('/financial-statements/download', { responseType: 'blob' }).then(unwrap);

export const downloadComputedFinancialStatements = (params: {
  start_date: string;
  end_date: string;
  company?: string;
}) =>
  api
    .get<Blob>('/financial-statements/computed/download', { params, responseType: 'blob' })
    .then(unwrap);

// ── School Assets ──────────────────────────────────────────────────────────────

export const getAssets = (params?: { as_at?: string }) =>
  api.get<Asset[]>('/assets/', { params }).then(unwrap);

export const getAssetCategories = () =>
  api.get<string[]>('/assets/categories').then(unwrap);

export const getAssetsSummary = (params: { start_date: string; end_date: string }) =>
  api.get<AssetsSummary>('/assets/summary', { params }).then(unwrap);

export const createAsset = (body: AssetCreate) =>
  api.post<Asset>('/assets/', body).then(unwrap);

export const updateAsset = (id: number, body: Partial<AssetCreate>) =>
  api.put<Asset>(`/assets/${id}`, body).then(unwrap);

export const deleteAsset = (id: number) =>
  api.delete<void>(`/assets/${id}`).then(unwrap);

export const login = (email: string, password: string) =>
  api.post<{ access_token: string; token_type: string; school_id: number | null }>(
    '/auth/login', { email, password },
  ).then(unwrap);

export const register = (email: string, password: string, schoolName: string, fullName?: string) =>
  api.post<User>('/auth/register', { email, password, full_name: fullName, school_name: schoolName }).then(unwrap);

export const verifyEmail = (token: string, password: string) =>
  api.post<{ message: string }>('/auth/verify-email', { token, password }).then(unwrap);

export const resendEmailVerification = (email: string) =>
  api.post<{ message: string }>('/auth/resend-verification', { email }).then(unwrap);

export const requestPasswordReset = (email: string) =>
  api.post<{ message: string }>('/auth/forgot-password', { email }).then(unwrap);

export const resetPassword = (token: string, newPassword: string) =>
  api.post<{ message: string }>('/auth/reset-password', { token, new_password: newPassword }).then(unwrap);

export const changePassword = (currentPassword: string, newPassword: string) =>
  api.post<{ message: string }>('/auth/change-password', { current_password: currentPassword, new_password: newPassword }).then(unwrap);

export const getCurrentUser = () =>
  api.get('/auth/me').then(unwrap);

export interface SchoolContext {
  id: number;
  name: string;
  role: string;
}

export const getMySchools = () =>
  api.get<SchoolContext[]>('/schools/mine').then(unwrap);

export const createSchool = (name: string) =>
  api.post<SchoolContext>('/schools', { name }).then(unwrap);

// ── User Management (admin-only) ─────────────────────────────────────────────

export const listUsers = () =>
  api.get<User[]>('/users').then(unwrap);

export const updateUser = (id: number, body: UserAdminUpdate) =>
  api.patch<User>(`/users/${id}`, body).then(unwrap);

// ── Roles & Permissions (admin-only) ─────────────────────────────────────────

export const listRoles = () =>
  api.get<Role[]>('/roles').then(unwrap);

export const listPermissions = () =>
  api.get<Permission[]>('/roles/permissions').then(unwrap);

export const createRole = (body: RoleIn) =>
  api.post<Role>('/roles', body).then(unwrap);

export const updateRole = (id: number, body: RoleIn) =>
  api.put<Role>(`/roles/${id}`, body).then(unwrap);

export const deleteRole = (id: number) =>
  api.delete<void>(`/roles/${id}`).then(unwrap);

// ── Staff Directory ───────────────────────────────────────────────────────────

export const listStaffMembers = (activeOnly = false) =>
  api.get<StaffMember[]>('/staff-directory/', { params: { active_only: activeOnly } }).then(unwrap);

export const createStaffMember = (body: StaffMemberIn) =>
  api.post<StaffMember>('/staff-directory/', body).then(unwrap);

export const updateStaffMember = (id: number, body: StaffMemberIn) =>
  api.put<StaffMember>(`/staff-directory/${id}`, body).then(unwrap);

export const deleteStaffMember = (id: number) =>
  api.delete<void>(`/staff-directory/${id}`).then(unwrap);

export const getStaffAISummary = () =>
  api.get<TransactionAISummary>('/staff-directory/ai-summary').then(unwrap);

// ── Classes ────────────────────────────────────────────────────────────────

export const listClasses = () =>
  api.get<Class[]>('/classes/').then(unwrap);

export const listTeachers = () =>
  api.get<Teacher[]>('/classes/teachers').then(unwrap);

export const createClass = (body: ClassIn) =>
  api.post<Class>('/classes/', body).then(unwrap);

export const updateClass = (id: number, body: ClassUpdate) =>
  api.patch<Class>(`/classes/${id}`, body).then(unwrap);

// ── Payment Types ────────────────────────────────────────────────────────────

export const listPaymentTypes = () =>
  api.get<PaymentTypeOut[]>('/payment-types/').then(unwrap);

export const createPaymentType = (body: PaymentTypeIn) =>
  api.post<PaymentTypeOut>('/payment-types/', body).then(unwrap);

export const updatePaymentType = (id: number, body: PaymentTypeUpdate) =>
  api.patch<PaymentTypeOut>(`/payment-types/${id}`, body).then(unwrap);

// ── Charges ("payments" owed by a class or a student) ────────────────────────

export const listCharges = (termId: number) =>
  api.get<Charge[]>('/charges/', { params: { term_id: termId } }).then(unwrap);

export const createCharge = (body: ChargeIn) =>
  api.post<Charge>('/charges/', body).then(unwrap);

export const updateCharge = (id: number, body: { name: string; amount: number }) =>
  api.patch<Charge>(`/charges/${id}`, body).then(unwrap);

export const deleteCharge = (id: number) =>
  api.delete(`/charges/${id}`);

// ── Students ───────────────────────────────────────────────────────────────

export const listStudents = () =>
  api.get<Student[]>('/students/').then(unwrap);

/** A null class moves each student one class up. */
export const promoteStudents = (termId: number, classCode: string | null, studentIds: number[]) =>
  api.post<{ moved: number; skipped: number }>('/students/promote', { term_id: termId, class_code: classCode, student_ids: studentIds }).then(unwrap);

export const createStudent = (body: StudentIn, idempotencyKey: string) =>
  api.post<Student>('/students/', body, { headers: { 'Idempotency-Key': idempotencyKey } }).then(unwrap);

export const updateStudent = (id: number, body: StudentIn) =>
  api.patch<Student>(`/students/${id}`, body).then(unwrap);

export const createEnrollment = (studentId: number, body: EnrollmentIn) =>
  api.post<Enrollment>(`/students/${studentId}/enrollments`, body).then(unwrap);

export const listEnrollmentsForTerm = (termId: number) =>
  api.get<EnrollmentForTerm[]>('/students/enrollments', { params: { term_id: termId } }).then(unwrap);

export const getStudentStatement = (studentId: number) =>
  api.get<StudentStatement>(`/students/${studentId}/statement`).then(unwrap);

export const recordStudentPayment = (studentId: number, body: RecordPaymentIn, idempotencyKey: string) =>
  api.post<StudentPayment>(`/students/${studentId}/payments/record`, body, { headers: { 'Idempotency-Key': idempotencyKey } }).then(unwrap);

export const linkStudentPayment = (studentId: number, body: { enrollment_id: number; transaction_id: number; charge_id: number }) =>
  api.post<StudentPayment>(`/students/${studentId}/payments`, body).then(unwrap);

export const undoStudentPayment = (paymentId: number) =>
  api.delete(`/students/payments/${paymentId}`);

export const autoMatchStudentPayments = () =>
  api.post<{ matched: number; checked: number; held_for_review: number }>('/students/auto-match').then(unwrap);

// ── Staff Loans ───────────────────────────────────────────────────────────────

export const listStaffLoans = () =>
  api.get<StaffLoan[]>('/staff-loans/').then(unwrap);

export const createStaffLoan = (body: StaffLoanIn) =>
  api.post<StaffLoan>('/staff-loans/', body).then(unwrap);

export const updateStaffLoan = (id: number, body: StaffLoanIn) =>
  api.put<StaffLoan>(`/staff-loans/${id}`, body).then(unwrap);

export const deleteStaffLoan = (id: number) =>
  api.delete<void>(`/staff-loans/${id}`).then(unwrap);

export const addLoanPayment = (loanId: number, body: LoanPaymentIn) =>
  api.post<LoanPayment>(`/staff-loans/${loanId}/payments`, body).then(unwrap);

export const updateLoanPayment = (loanId: number, paymentId: number, body: LoanPaymentIn) =>
  api.put<LoanPayment>(`/staff-loans/${loanId}/payments/${paymentId}`, body).then(unwrap);

export const deleteLoanPayment = (loanId: number, paymentId: number) =>
  api.delete<void>(`/staff-loans/${loanId}/payments/${paymentId}`).then(unwrap);

export const matchLoanTransactions = (loanId: number, year: number, month: number) =>
  api.get<MatchedTransaction[]>(`/staff-loans/${loanId}/match-transactions`, { params: { year, month } }).then(unwrap);

// ── Advance Payment (IOU) ────────────────────────────────────────────────────────

export const listAdvancePayments = () =>
  api.get<AdvancePayment[]>('/advance-payments/').then(unwrap);

export const createAdvancePayment = (body: AdvancePaymentIn) =>
  api.post<AdvancePayment>('/advance-payments/', body).then(unwrap);

export const updateAdvancePayment = (id: number, body: AdvancePaymentIn) =>
  api.put<AdvancePayment>(`/advance-payments/${id}`, body).then(unwrap);

export const deleteAdvancePayment = (id: number) =>
  api.delete<void>(`/advance-payments/${id}`).then(unwrap);

// ── School Loans (loans the school has borrowed) ───────────────────────────────

export const listSchoolLoans = () =>
  api.get<SchoolLoan[]>('/school-loans/').then(unwrap);

export const createSchoolLoan = (body: SchoolLoanIn, idempotencyKey?: string) =>
  api.post<SchoolLoan>('/school-loans/', body, idempotencyKey ? { headers: { 'Idempotency-Key': idempotencyKey } } : undefined).then(unwrap);

export const updateSchoolLoan = (id: number, body: SchoolLoanIn) =>
  api.put<SchoolLoan>(`/school-loans/${id}`, body).then(unwrap);

export const deleteSchoolLoan = (id: number) =>
  api.delete<void>(`/school-loans/${id}`).then(unwrap);

export const addSchoolLoanPayment = (loanId: number, body: SchoolLoanPaymentIn, idempotencyKey?: string) =>
  api.post<SchoolLoanPaymentOut>(`/school-loans/${loanId}/payments`, body, idempotencyKey ? { headers: { 'Idempotency-Key': idempotencyKey } } : undefined).then(unwrap);

export const updateSchoolLoanPayment = (loanId: number, paymentId: number, body: SchoolLoanPaymentIn) =>
  api.put<SchoolLoanPaymentOut>(`/school-loans/${loanId}/payments/${paymentId}`, body).then(unwrap);

export const deleteSchoolLoanPayment = (loanId: number, paymentId: number) =>
  api.delete<void>(`/school-loans/${loanId}/payments/${paymentId}`).then(unwrap);

export const matchSchoolLoanTransactions = (loanId: number, year: number, month: number, txType: 'income' | 'expense' = 'expense') =>
  api.get<MatchedTransaction[]>(`/school-loans/${loanId}/match-transactions`, { params: { year, month, tx_type: txType } }).then(unwrap);

export const suggestUntrackedLoanTransactions = () =>
  api.get<MatchedTransaction[]>('/school-loans/suggestions').then(unwrap);

// ── Payroll ───────────────────────────────────────────────────────────────────

export const computePayroll = (year: number, month: number) =>
  api.get<PayrollLine[]>('/payroll/compute', { params: { year, month } }).then(unwrap);

export const processPayroll = (
  year: number, month: number, lines: PayrollLineIn[], idempotencyKey?: string, schedule?: PayrollScheduleLineIn[],
) =>
  api.post<PayrollEntryOut[]>(
    '/payroll/process',
    schedule ? { year, month, lines, schedule } : { year, month, lines },
    idempotencyKey ? { headers: { 'Idempotency-Key': idempotencyKey } } : undefined,
  ).then(unwrap);

export const getNextPayrollMonth = () =>
  api.get<NextPayrollMonth>('/payroll/next-month').then(unwrap);

export const getPayrollEntries = (year: number, month: number) =>
  api.get<PayrollEntryOut[]>('/payroll/entries', { params: { year, month } }).then(unwrap);

export const resetPayroll = (year: number, month: number) =>
  api.post<{ reset: number }>('/payroll/reset', null, { params: { year, month } }).then(unwrap);

export const getSavedReconciliation = (year: number, month: number) =>
  api.get<PayrollReconcileResult | null>('/payroll/reconcile/saved', { params: { year, month } }).then(unwrap);

export const addOtherDeduction = (year: number, month: number, staffId: number, amount: number) =>
  api.post<{ staff_id: number; other_deductions: number; net_salary: number }>('/payroll/other-deduction', { year, month, staff_id: staffId, amount }).then(unwrap);

export const reconcilePayroll = (file: File, year: number, month: number) => {
  const form = new FormData();
  form.append('file', file);
  form.append('year', String(year));
  form.append('month', String(month));
  return api
    .post<PayrollReconcileResult>('/payroll/reconcile', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

// ── Inventory ────────────────────────────────────────────────────────────────

export const getInventoryCategories = () =>
  api.get<string[]>('/inventory/items/categories').then(unwrap);

export const listInventoryItems = (params?: { active_only?: boolean; low_stock_only?: boolean }) =>
  api.get<InventoryItem[]>('/inventory/items', { params }).then(unwrap);

export const createInventoryItem = (body: InventoryItemIn) =>
  api.post<InventoryItem>('/inventory/items', body).then(unwrap);

export const updateInventoryItem = (id: number, body: InventoryItemIn) =>
  api.put<InventoryItem>(`/inventory/items/${id}`, body).then(unwrap);

export const deleteInventoryItem = (id: number) =>
  api.delete<void>(`/inventory/items/${id}`).then(unwrap);

export const listStockRequests = (params?: { request_type?: string; status?: string; item_id?: number }) =>
  api.get<StockRequest[]>('/inventory/requests', { params }).then(unwrap);

export const createStockRequest = (body: StockRequestIn) =>
  api.post<StockRequest>('/inventory/requests', body).then(unwrap);

export const updateStockRequest = (id: number, body: StockRequestIn) =>
  api.put<StockRequest>(`/inventory/requests/${id}`, body).then(unwrap);

export const deleteStockRequest = (id: number) =>
  api.delete<void>(`/inventory/requests/${id}`).then(unwrap);

export const fulfillStockRequest = (id: number) =>
  api.post<StockRequest>(`/inventory/requests/${id}/fulfill`).then(unwrap);

export const cancelStockRequest = (id: number) =>
  api.post<StockRequest>(`/inventory/requests/${id}/cancel`).then(unwrap);

export const listStockMovements = (params?: {
  item_id?: number;
  movement_type?: string;
  start_date?: string;
  end_date?: string;
}) => api.get<StockMovement[]>('/inventory/movements', { params }).then(unwrap);

export const getSalesSummary = (params?: { start_date?: string; end_date?: string }) =>
  api.get<SalesSummary>('/inventory/sales-summary', { params }).then(unwrap);

export const getItemsReport = (params?: { start_date?: string; end_date?: string }) =>
  api.get<ItemReport[]>('/inventory/reports/items', { params }).then(unwrap);

export const adjustStock = (body: StockAdjustmentIn) =>
  api.post<StockMovement>('/inventory/movements/adjust', body).then(unwrap);

// School Profile — singleton school identity (name, contacts, logo)
export const getSchoolProfile = () =>
  api.get<SchoolProfile>('/school-profile').then(unwrap);

export const updateSchoolProfile = (body: SchoolProfileIn) =>
  api.put<SchoolProfile>('/school-profile', body).then(unwrap);

export const getAppSettings = () =>
  api.get<AppSettings>('/settings').then(unwrap);

export const updateAppSettings = (body: Partial<AppSettings>) =>
  api.patch<AppSettings>('/settings', body).then(unwrap);

export const uploadSchoolLogo = (file: File) => {
  const formData = new FormData();
  formData.append('file', file);
  return api
    .post<SchoolProfile>('/school-profile/logo', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

// ── Teacher/Staff Bonuses ────────────────────────────────────────────────────

export const getBonusTypes = (activeOnly = false) =>
  api.get<BonusType[]>('/teacher-bonuses/types', { params: { active_only: activeOnly } }).then(unwrap);

export const createBonusType = (body: BonusTypeIn) =>
  api.post<BonusType>('/teacher-bonuses/types', body).then(unwrap);

export const updateBonusType = (id: number, body: BonusTypeIn) =>
  api.put<BonusType>(`/teacher-bonuses/types/${id}`, body).then(unwrap);

export const deleteBonusType = (id: number) =>
  api.delete<void>(`/teacher-bonuses/types/${id}`).then(unwrap);

export const listTeacherBonuses = (params?: {
  staff_id?: number;
  bonus_type?: string;
  period_year?: number;
  period_month?: number;
}) => api.get<TeacherBonus[]>('/teacher-bonuses/', { params }).then(unwrap);

export const createTeacherBonus = (body: TeacherBonusIn) =>
  api.post<TeacherBonus>('/teacher-bonuses/', body).then(unwrap);

export const updateTeacherBonus = (id: number, body: TeacherBonusIn) =>
  api.put<TeacherBonus>(`/teacher-bonuses/${id}`, body).then(unwrap);

export const deleteTeacherBonus = (id: number) =>
  api.delete<void>(`/teacher-bonuses/${id}`).then(unwrap);

// ── Chart of Accounts and accounting reports ─────────────────────────────────

export const getChartOfAccounts = () => api.get<ChartResponse>('/accounting/chart').then(unwrap);

/** Import the chart bundled with the app, or the CSV file given. */
export const importChartOfAccounts = (file?: File) => {
  const form = new FormData();
  if (file) form.append('file', file);
  return api
    .post<ChartImportResult>('/accounting/chart/import', file ? form : null, file ? { headers: { 'Content-Type': 'multipart/form-data' } } : undefined)
    .then(unwrap);
};

export const getAccountMappings = () => api.get<MappingsResponse>('/accounting/mappings').then(unwrap);

export const setAccountMapping = (category: string, type: 'income' | 'expense', accountCode: string | null) =>
  api.put('/accounting/mappings', { category, type, account_code: accountCode }).then(unwrap);

export const applyMappingSuggestions = () =>
  api.post<{ applied: number; without_suggestion: number }>('/accounting/mappings/apply-suggestions').then(unwrap);

export const aiSuggestMappings = () =>
  api.post<{ applied: number; without_suggestion: number }>('/accounting/mappings/ai-suggest', null, { timeout: 300000 }).then(unwrap);

export const getProfitAndLoss = (startDate: string, endDate: string) =>
  api.get<ProfitAndLoss>('/accounting/profit-and-loss', { params: { start_date: startDate, end_date: endDate } }).then(unwrap);

export const getTrialBalance = (startDate: string, endDate: string) =>
  api.get<TrialBalance>('/accounting/trial-balance', { params: { start_date: startDate, end_date: endDate } }).then(unwrap);

export const getLedger = (account: string, startDate: string, endDate: string) =>
  api.get<Ledger>('/accounting/ledger', { params: { account, start_date: startDate, end_date: endDate } }).then(unwrap);

// Financial Reports hub
export const getFinancialReport = (slug: string, params: { as_at?: string; start_date?: string }) =>
  api.get<FinancialReport>(`/financial-reports/${slug}`, { params }).then(unwrap);

export const setStudentDiscount = (enrollmentId: number, discount: Discount | null) =>
  api.put(`/students/enrollments/${enrollmentId}/discount`, { discount }).then(unwrap);

export const listFamilies = () => api.get<Family[]>('/families/').then(unwrap);

export const listFamiliesForTerm = (termId: number) => api.get<FamilyTerm[]>(`/families/term/${termId}`).then(unwrap);

export const createFamily = (body: FamilyIn) => api.post<Family>('/families/', body).then(unwrap);

export const updateFamily = (id: number, body: FamilyIn) => api.patch<Family>(`/families/${id}`, body).then(unwrap);

export const deleteFamily = (id: number) => api.delete(`/families/${id}`).then(unwrap);

export const recordFamilyPayment = (
  id: number, body: { term_id: number; amount: number; date: string; description?: string; is_new_money: boolean }, idempotencyKey: string,
) => api.post<StudentPayment>(`/families/${id}/payments/record`, body, { headers: { 'Idempotency-Key': idempotencyKey } }).then(unwrap);

export const linkFamilyPayment = (id: number, body: { term_id: number; transaction_id: number }) =>
  api.post<StudentPayment>(`/families/${id}/payments`, body).then(unwrap);

export interface SchoolRequest {
  id: number;
  name: string;
  requested_at: string | null;
  registrant_email: string | null;
  registrant_name: string | null;
  email_verified: boolean;
}

export interface SchoolDecision {
  id: number;
  school_name: string;
  registrant_email: string | null;
  decision: 'approved' | 'rejected';
  decided_by: string;
  decided_at: string;
}

export const listSchoolDecisions = () =>
  api.get<SchoolDecision[]>('/platform/school-requests/decisions').then(unwrap);

export const listSchoolRequests = () =>
  api.get<SchoolRequest[]>('/platform/school-requests').then(unwrap);

export const approveSchoolRequest = (id: number) =>
  api.post<{ message: string }>(`/platform/school-requests/${id}/approve`).then(unwrap);

export const rejectSchoolRequest = (id: number) =>
  api.post<{ message: string }>(`/platform/school-requests/${id}/reject`).then(unwrap);

// ── Payment checklist ─────────────────────────────────────────────────────────

export interface ChecklistRow {
  transaction_id: number;
  date: string;
  amount: number;
  description: string;
  payment_id: number | null;
  student_id: number | null;
  student_name: string | null;
  class_code: string | null;
  verified: boolean;
  receipt_number: string | null;
  complete: boolean;
}

export const getPaymentChecklist = (termId: number) =>
  api.get<ChecklistRow[]>('/payment-checklist', { params: { term_id: termId } }).then(unwrap);

export const uploadReceipt = (paymentId: number, receiptNumber: string, file: File) => {
  const form = new FormData();
  form.append('receipt_number', receiptNumber);
  form.append('file', file);
  return api
    .post<{ receipt_number: string }>(`/payment-checklist/${paymentId}/receipt`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then(unwrap);
};

export const getReceiptPhoto = (paymentId: number) =>
  api.get<Blob>(`/payment-checklist/${paymentId}/receipt`, { responseType: 'blob' }).then(unwrap);
