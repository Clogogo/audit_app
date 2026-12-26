// ── Authentication ────────────────────────────────────────────────────────────

export interface Role {
  id: number;
  name: string;
  description: string | null;
  is_system: boolean;
  permissions: string[];
}

export interface RoleIn {
  name: string;
  description?: string | null;
  permission_keys: string[];
}

export interface Permission {
  key: string;
  label: string;
}

export interface User {
  id: number;
  email: string;
  full_name?: string;
  is_active: boolean;
  is_platform_admin?: boolean;
  role: Role | null;
  created_at: string;
}

export interface UserAdminUpdate {
  is_active?: boolean;
  role_id?: number | null;
  full_name?: string;
}

// ── Transactions ──────────────────────────────────────────────────────────────

export type TransactionType = 'expense' | 'income' | 'transfer';

export type MatchStatus = 'unmatched' | 'matched' | 'discrepancy';

export interface Transaction {
  id: number;
  type: TransactionType;
  amount: number;
  currency: string;
  category: string;
  description: string;
  date: string;
  vendor: string;
  bank?: string;
  bank_account_id?: number;
  file_id?: number;
  created_at: string;
  updated_at: string;
  // Duplicate detection fields
  is_potential_duplicate?: boolean;
  duplicate_of_id?: number;
  duplicate_reviewed?: boolean;
  duplicate_confidence?: number;
  student_name?: string | null; // Duplicates queue only
  split_parent_id?: number | null;
  split_lines?: TransactionSplitLine[];
}

export interface TransactionSplitLine {
  id: number;
  type: TransactionType;
  amount: number;
  currency: string;
  category: string;
  description: string;
  date: string;
  vendor?: string | null;
  split_parent_id?: number | null;
}

export interface TransactionSplitIn {
  amount: number;
  category: string;
  description: string;
  vendor?: string;
}

export interface TransactionCreate {
  type: TransactionType;
  amount: number;
  currency?: string;
  category: string;
  description: string;
  date: string;
  vendor?: string;
  bank?: string;
  file_id?: number;
}

export interface PaginatedTransactions {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
}

export interface TransactionSummary {
  total_income: number;
  total_expenses: number;
  balance: number;
  by_category: Record<string, number>;
  expense_by_category: Record<string, number>;
  income_by_category: Record<string, number>;
  monthly: Array<{ month: string; income: number; expenses: number }>;
}

export interface TransactionAISummary {
  narrative: string | null;
  available: boolean;
}

export interface BankStatement {
  id: number;
  bank_name: string;
  account_last4?: string;
  statement_period_start?: string;
  statement_period_end?: string;
  file_path: string;
  file_type: 'csv' | 'excel' | 'pdf';
  status: 'pending' | 'reconciled';
  created_at: string;
  transaction_count?: number;
  matched_count?: number;
}

export interface BankTransaction {
  id: number;
  statement_id: number;
  date: string;
  description: string;
  amount: number;
  transaction_type: 'debit' | 'credit';
  reference?: string;
  matched_transaction_id?: number;
  match_status: MatchStatus;
  match_confidence?: number;
  suggested_category?: string;
  suggested_type?: TransactionType;
  created_at: string;
}

export interface ReconciliationStatus {
  statement_id: number;
  total: number;
  matched: number;
  unmatched: number;
  discrepancies: number;
}

export interface BankAccount {
  id: number;
  bank_name: string;
  account_holder_name?: string;
  account_number?: string;
  opening_balance?: number | null;
  opening_balance_date?: string | null;
  current_balance?: number | null;
  created_at: string;
  transaction_count?: number;
}

export interface BankAccountCreate {
  bank_name: string;
  account_holder_name?: string;
  account_number?: string;
  opening_balance?: number | null;
  opening_balance_date?: string | null;
  current_balance?: number | null;
}

export interface Term {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
  closing_date: string | null;
  /** The dates whose money counts for this term. */
  period_start: string;
  period_end: string;
  term_number?: number | null;
  academic_year?: number | null;
  created_at: string;
}

export interface TermCreate {
  name: string;
  start_date: string;
  end_date: string;
  closing_date?: string | null;
  term_number?: number | null;
  academic_year?: number | null;
}

export interface PaymentTypeRef {
  id: number;
  key: string;
  label: string;
}

export interface Teacher {
  id: number;
  full_name: string;
  role: string | null;
}

export interface Class {
  code_locked?: boolean;
  id: number;
  code: string;
  name: string;
  teacher_id: number | null;
  teacher_name: string | null;
  is_active: boolean;
  created_at: string;
}

export interface NewCharge {
  name: string;
  amount: number;
  payment_type?: string; // left out, the payment's name is its type
  active?: boolean;      // for a new name: offer it again
}

export interface ClassUpdate {
  name: string;
  code?: string;
  is_active: boolean;
  teacher_id?: number | null;
  term_id?: number;
  add_charges?: NewCharge[];
  remove_charge_ids?: number[];
}

export interface ClassIn extends Omit<ClassUpdate, 'is_active'> {
  code: string;
}

/** A fee owed by a class or a single student — shown as a "payment" in the UI. */
export interface Charge {
  id: number;
  name: string;
  amount: number;
  payment_type: string;
  term_id: number;
  class_code: string | null;
  student_id: number | null;
  target_name: string;
  student_count: number;
  collected: number;
  /** false once money was recorded directly against it */
  removable: boolean;
  /** what the students owe for it, after discounts */
  expected: number;
}

export interface ChargeIn {
  name: string;
  amount: number;
  payment_type?: string; // left out, the payment's name is its type
  active?: boolean;      // for a new name: offer it again
  term_id: number;
  class_code?: string;
  student_id?: number;
}

export interface ChargeStatus {
  id: number;
  name: string;
  payment_type: string;
  amount: number;       // what this student owes, after any discount
  full_amount: number;
  paid: number;
}

/** A discount off the ticked fees; null means the class fees as they are. */
export interface Discount {
  type: 'percent' | 'fixed';
  value: number;
  charge_ids: number[];
}

export interface Student {
  id: number;
  name: string;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  is_active: boolean;
  created_at: string;
  current_payment_reference?: string | null;
  /** From the latest term they were enrolled in. */
  current_class?: string | null;
}

export interface StudentIn {
  name: string;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  is_active?: boolean;
  /** enroll in the same request, when adding a student */
  enroll?: EnrollmentIn;
}

export interface Enrollment {
  id: number;
  student_id: number;
  term_id: number;
  class_code: string;
  serial_number: number;
  payment_reference: string;
  created_at: string;
}

export interface EnrollmentIn {
  term_id: number;
  class_code: string;
  discount?: Discount | null;
}

export interface Receipt {
  id: number;
  label: string;
  amount: number;
  date: string;
  match_method: string;
}

export interface EnrollmentForTerm {
  enrollment_id: number;
  student_id: number;
  student_name: string;
  class_code: string;
  serial_number: number;
  payment_reference: string;
  charges: ChargeStatus[];
  receipts: Receipt[];
  total_due: number;
  amount_paid: number;
  paid: number;              // of this term's fees, from anywhere
  brought_forward: number;   // unpaid from earlier terms
  credit: number;            // paid above all fees so far
  from_family: number;
  from_other_terms: number;
  discount: Discount | null;
  family_id: number | null;
  family_name: string | null;
}

export interface FamilyIn {
  name: string;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  /** in the order they are paid */
  student_ids: number[];
}

export interface Family extends FamilyIn {
  id: number;
  prefix: string;
}

export interface FamilyMember {
  student_id: number;
  student_name: string;
  class_code: string | null;
  payment_reference: string | null;
  discounted: boolean;
  total_due: number;
  paid: number;
  owing: number;
}

export interface FamilyTerm extends Family {
  payment_reference: string | null;
  members: FamilyMember[];
  total_due: number;
  paid: number;
  owing: number;
  credit: number;
  receipts: Receipt[];
}

export type PaymentType = string;

export interface PaymentTypeOut {
  id: number;
  key: string;
  label: string;
  is_active: boolean;
  created_at: string;
  used_names?: string[];
}

export interface PaymentTypeIn {
  key: string;
  label: string;
  is_active?: boolean;
}

export interface PaymentTypeUpdate {
  label: string;
  is_active: boolean;
}

export interface StudentPayment {
  id: number;
  enrollment_id: number;
  transaction_id: number;
  match_method: string;
  payment_type: PaymentType;
  created_at: string;
}

export interface StudentStatementLine {
  id: string;
  date: string;
  term: string;
  description: string;
  reference: string | null;
  debit: number;
  credit: number;
  match_method: string | null;
  bank_confirmed: boolean;
  allocation: string | null;
}

export interface StudentStatement {
  student_id: number;
  student_name: string;
  lines: StudentStatementLine[];
}

export interface RecordPaymentIn {
  enrollment_id: number;
  amount: number;
  date: string;
  charge_id?: number;
  payment_type?: PaymentType;
  description?: string | null;
  is_new_money?: boolean; // staff saw the matching bank payments: it is none of them
}

export interface BankPaymentCandidate {
  id: number;
  date: string;
  amount: number;
  description: string;
  bank: string | null;
}

export interface AuditLogEntry {
  entity_name?: string | null;
  id: number;
  entity_type: string;
  entity_id: number;
  action: string;
  old_values?: Record<string, unknown>;
  new_values?: Record<string, unknown>;
  timestamp: string;
}

// ── Batch Upload ──────────────────────────────────────────────────────────────

// ── Statement Import ──────────────────────────────────────────────────────────

export interface StatementImportItem {
  bank_transaction_id: number;
  amount: number;
  currency: string;
  category: string;
  description: string;
  date: string;
  vendor?: string;
  type: TransactionType;
}

export interface StatementImportRequest {
  items: StatementImportItem[];
}

export interface StatementImportResult {
  saved: number;            // new transactions created
  reconciled: number;       // duplicates linked to reconciliation
  duplicates_flagged: number;   // duplicates flagged for manual review
  duplicates_resolved: number;  // duplicates auto-resolved
  statement_id: number;
}

export interface ValidationCheck {
  name: string;
  status: 'pass' | 'warn' | 'fail';
  message: string;
  count: number;
  details: Record<string, unknown>[];
}

export interface ValidationReport {
  statement_id: number;
  total_transactions: number;
  can_import: boolean;
  error_count: number;
  warning_count: number;
  checks: ValidationCheck[];
}

export const EXPENSE_CATEGORIES = [
  // Staff & directors
  'Salary and Wages',
  'IOU (Advance Salary)',
  'Employee Benefit Expenses',
  'Directors Emoluments',
  'Directors Expenses',
  'Staff Allowances',
  'Staff Loan Written Off',
  'Staff Gratuity',
  'Pension and Gratuity',
  'Other Staff & Related Cost',
  // Non-cash / statutory
  'Depreciation',
  'Amortisation of Intangible Assets',
  'Government and Regulatory Costs',
  'Bad Debt Written Off',
  'Loans',
  'Interest Expense',
  'Bank Charges',
  'Audit Fees',
  'Other Professional Fees',
  'AMCON Charges',
  'Realized Foreign Exchange Loss',
  'Fines',
  'Penalties',
  'Other Statutory Charges & Levies',
  'Licences & Leases Charges',
  'Permits',
  'Rates',
  'Royalties',
  // Marketing & relations
  'Advertisement & Promotion',
  'Corporate Promotion',
  'Public Relation',
  'Publication Cost',
  'Newspaper & Periodicals',
  'Trade Fairs & Exhibitions',
  'Sponsorship',
  'Corporate Social Responsibilities',
  'Donations',
  // Operating costs
  'Rent & Rates',
  'Rooms/Accommodation Cost',
  'Head Office Cost',
  'Electricity & Power',
  'Utilities',
  'Internet Cost',
  'Telephone',
  'Postages',
  'Fuel Expenses',
  'AGO-Diesel',
  'PMS',
  'Generator Expenses',
  'Repairs and Maintenance',
  'Security Expenses',
  'Cleaning & Janitorial Services',
  'Health, Safety and Environmental Expenses',
  'Medical Expenses',
  'Entertainment Expenses',
  'Stationeries Expenses',
  'Software Maintenance',
  'Website Design & Maintenance',
  'Subscription & Dues',
  'Service Charge',
  'Training and Development',
  'Research Cost',
  'Outsourcing Services Expenses',
  'Selling & Distribution Expenses',
  'Freight & Transport Expenses',
  'Transport of Supplies',
  'Travel Expenses',
  'Loss on Sale of Property, Plant and Equipment',
  'Capital Project',
  // School-operational (school both buys and sells these)
  'Books',
  'Uniform',
  'Exam',
  // System
  'Internal Transfer',
  'Suspense / Refunds payable',
  'Other',
];

export const INCOME_CATEGORIES = [
  'School Fees',
  'Exam',
  'Stationery',
  'Books',
  'Uniform',
  'Software',
  'Fund from Director',
  "Director's Loan",
  'Freelance',
  'Investment',
  'Business',
  'Loans',
  'Gift',
  'Refund',
  'Internal Transfer',
  'Suspense / Refunds payable',
  'Other',
];
// ── LLM Bank Statement Parsing ────────────────────────────────────────────────

export interface LLMBankStatementMetadata {
  bank_name: string;
  account_number?: string;
  account_holder?: string;
  statement_period_start?: string;
  statement_period_end?: string;
  opening_balance?: number;
  closing_balance?: number;
  currency: string;
  statement_date?: string;
}

export interface LLMBankTransactionItem {
  date: string;
  description: string;
  amount: number;
  transaction_type: 'debit' | 'credit';
  balance_after?: number;
  reference?: string;
  vendor?: string;
  category_suggested?: string;
  confidence: number;
}

export interface LLMStatementParseResult {
  metadata: LLMBankStatementMetadata;
  transactions: LLMBankTransactionItem[];
  extraction_quality: 'high' | 'medium' | 'low';
  validation_issues: string[];
}

export interface LLMStatementUploadResult {
  statement_id: number;
  file_name: string;
  bank_name: string;
  statement_period_start?: string;
  statement_period_end?: string;
  transaction_count: number;
  extraction_quality: 'high' | 'medium' | 'low';
  validation_issues: string[];
  metadata: LLMBankStatementMetadata;
}

export interface LLMStatementImportItem {
  transaction_index: number;
  amount: number;
  currency: string;
  category: string;
  description: string;
  date: string;
  vendor?: string;
  type: TransactionType;
}

export interface LLMStatementImportRequest {
  statement_id: number;
  items: LLMStatementImportItem[];
  bank_account_id?: number;
}

export interface LLMStatementImportResult {
  saved: number;
  reconciled: number;
  statement_id: number;
}

// ── Bank Account Reports ──────────────────────────────────────────────────────

export interface BankAccountReportSummary {
  bank_account_id: number;
  bank_name: string;
  account_holder_name: string | null;
  account_number: string | null;
  opening_balance: number;
  opening_balance_date: string | null;
  total_income: number;
  total_expense: number;
  total_transfer: number;
  net_amount: number;
  income_count: number;
  expense_count: number;
  transfer_count: number;
  total_transactions: number;
  first_transaction_date: string | null;
  last_transaction_date: string | null;
  currency: string;
}

export interface BankAccountReport extends BankAccountReportSummary {
  expense_by_category: Record<string, number>;
  income_by_category: Record<string, number>;
  monthly_breakdown: Record<string, { income: number; expense: number; transfer: number }>;
}

// ── School Financial Statements ──────────────────────────────────────────────

export interface FSLineItem {
  label: string;
  amount: number | string | null;
}

export interface FSProfitLoss {
  company: string;
  title: string;
  period: string;
  income_items: FSLineItem[];
  total_income: number;
  expense_items: FSLineItem[];
  total_expenses: number;
  operating_profit: number;
  finance_cost_items: FSLineItem[];
  total_finance_costs: number;
  profit_before_tax: number;
  tax_items: FSLineItem[];
  total_tax: number;
  net_profit: string;
  notes: string[];
}

export interface FSFinancialPosition {
  company: string;
  title: string;
  as_at: string;
  non_current_asset_items: FSLineItem[];
  total_non_current_assets: number;
  current_asset_items: FSLineItem[];
  total_current_assets: number;
  total_assets: string;
  equity_items: FSLineItem[];
  total_equity: number;
  non_current_liability_items: FSLineItem[];
  total_liabilities: number;
  total_equity_and_liabilities: string;
  notes: string[];
}

export interface FSNoteLine {
  label: string;
  value: number | string | null;
}

export interface FSNote {
  title: string;
  lines: FSNoteLine[];
  table: (string | number)[][];
}

export interface FSLoanRow {
  month: string | null;
  opening_balance: number | null;
  payment: number | null;
  interest: number | null;
  principal: number | null;
  closing_balance: number | null;
}

export interface FSLoanSchedule {
  title: string;
  subtitle: string;
  period: string;
  columns: string[];
  rows: (string | number | null)[][];
  summary: FSNoteLine[];
}

export interface FinancialStatements {
  profit_loss: FSProfitLoss;
  financial_position: FSFinancialPosition;
  notes: FSNote[];
  loan_schedule: FSLoanSchedule;
}

export interface FSCashFlowItem {
  label: string;
  amount: number;
}

export interface FSCashFlowStatement {
  company: string;
  title: string;
  period: string;
  method: string;
  operating_items: FSCashFlowItem[];
  total_operating: number;
  investing_items: FSCashFlowItem[];
  total_investing: number;
  financing_items: FSCashFlowItem[];
  total_financing: number;
  net_movement: number;
  opening_cash: number;
  closing_cash: number;
  notes: string[];
}

export interface FSChangesInEquity {
  company: string;
  title: string;
  period: string;
  opening_retained_earnings: number;
  net_profit_for_period: number;
  dividends_drawings: number;
  closing_retained_earnings: number;
  note: string;
}

export interface FSNoteSubsection {
  subtitle: string;
  text: string;
}

export interface FSNoteLineItem {
  label: string;
  amount: number;
}

export interface FSPPEItem {
  name: string;
  category: string;
  purchase_date: string;
  cost: number;
  useful_life_years: number;
  residual_value: number;
  depreciation_method: string;
  period_depreciation: number;
  accumulated_depreciation: number;
  nbv: number;
}

export interface FSNoteSection {
  number: string;
  title: string;
  text?: string;
  subsections: FSNoteSubsection[];
  items?: FSNoteLineItem[] | FSPPEItem[];
  total?: number;
  total_cost?: number;
  total_period_dep?: number;
  total_accumulated_dep?: number;
  total_nbv?: number;
}

export interface FSSignatory {
  role: string;
  name: string;
  date: string;
}

export interface FSDirectorDeclaration {
  company: string;
  period_ended: string;
  clauses: string[];
  signatories: FSSignatory[];
  authority: string;
}

export interface FSAuditParagraph {
  heading: string;
  text?: string;
  list: string[];
}

export interface FSAuditorReport {
  status: string;
  type: string;
  company: string;
  period_ended: string;
  paragraphs: FSAuditParagraph[];
  disclaimer: string;
}

export interface FSComparatives {
  period: string;
  total_income: number;
  total_admin_expenses: number;
  total_finance_costs: number;
  operating_profit: number;
  profit_before_tax: number;
  total_tax: number;
  net_profit: number;
  total_asset_nbv: number;
  transaction_count: number;
}

export interface ComputedFinancialStatements {
  mode: 'computed';
  period: string;
  start_date: string;
  end_date: string;
  transaction_count: number;
  asset_count: number;
  total_asset_nbv: number;
  loan_repayments: number;
  loan_drawdowns: number;
  staff_loans_outstanding: number;
  profit_loss: FSProfitLoss;
  financial_position: FSFinancialPosition;
  cash_flow_statement: FSCashFlowStatement;
  changes_in_equity: FSChangesInEquity;
  notes: FSNoteSection[];
  director_declaration: FSDirectorDeclaration;
  auditor_report: FSAuditorReport;
  comparatives: FSComparatives;
}

// ── Staff Directory ───────────────────────────────────────────────────────────

export interface StaffMember {
  id: number;
  full_name: string;
  role: string | null;
  bank_name: string | null;
  account_number: string | null;
  monthly_gross: number;
  pension_annual?: number;
  nhf_annual?: number;
  nhis_annual?: number;
  life_insurance_annual?: number;
  home_loan_interest_annual?: number;
  rent_annual?: number;
  start_date: string | null;
  end_date: string | null;
  is_active: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffMemberIn {
  full_name: string;
  role?: string | null;
  bank_name?: string | null;
  account_number?: string | null;
  monthly_gross?: number;
  pension_annual?: number;
  nhf_annual?: number;
  nhis_annual?: number;
  life_insurance_annual?: number;
  home_loan_interest_annual?: number;
  rent_annual?: number;
  start_date?: string | null;
  end_date?: string | null;
  is_active?: boolean;
  notes?: string | null;
}

// ── Staff Loans ───────────────────────────────────────────────────────────────

export interface MatchedTransaction {
  id: number;
  date: string;
  amount: number;
  description: string;
  vendor: string | null;
  category: string;
}

export interface LoanPayment {
  id: number;
  loan_id: number;
  transaction_id: number | null;
  amount_paid: number;
  paid_date: string;
  notes: string | null;
  verified: boolean;
  matched_tx: MatchedTransaction | null;
  created_at: string;
  updated_at: string;
}

export interface LoanPaymentIn {
  amount_paid: number;
  paid_date: string;
  transaction_id?: number | null;
  notes?: string | null;
}

export interface StaffLoan {
  id: number;
  staff_id: number | null;
  employee_name: string;
  loan_amount: number;
  deduction_rate: number;
  deduction_start: string;
  notes: string | null;
  is_active: boolean;
  outstanding_today: number;
  total_paid: number;
  monthly_deduction_amount: number;
  payments: LoanPayment[];
  created_at: string;
  updated_at: string;
}

export interface StaffLoanIn {
  staff_id?: number | null;
  employee_name?: string;
  loan_amount: number;
  deduction_rate: number;
  deduction_start: string;
  notes?: string | null;
  is_active?: boolean;
}

// ── Advance Payment (IOU) ────────────────────────────────────────────────────────

export interface AdvancePayment {
  id: number;
  staff_id: number;
  staff_name: string;
  amount: number;
  remaining_amount: number;
  date_issued: string;
  transaction_id: number | null;
  is_recovered: boolean;
  recovered_period_year: number | null;
  recovered_period_month: number | null;
  notes: string | null;
  verified: boolean;
  matched_tx: MatchedTransaction | null;
  created_at: string;
  updated_at: string;
}

export interface AdvancePaymentIn {
  staff_id: number;
  amount: number;
  date_issued: string;
  transaction_id?: number | null;
  notes?: string | null;
}

// ── School Loans (loans the school has borrowed) ───────────────────────────────

export interface SchoolLoanPaymentOut {
  id: number;
  loan_id: number;
  transaction_id: number | null;
  amount_paid: number;
  interest_amount: number;
  misc_amount: number;
  principal_paid: number;
  paid_date: string;
  notes: string | null;
  verified: boolean;
  matched_tx: MatchedTransaction | null;
  created_at: string;
  updated_at: string;
}

export interface SchoolLoanPaymentIn {
  amount_paid: number;
  interest_amount?: number;
  misc_amount?: number;
  paid_date: string;
  transaction_id?: number | null;
  notes?: string | null;
}

export interface SchoolLoan {
  id: number;
  lender_name: string;
  loan_amount: number;
  interest_rate: number;
  total_interest_due: number;
  collected_date: string;
  transaction_id: number | null;
  verified: boolean;
  matched_tx: MatchedTransaction | null;
  notes: string | null;
  is_active: boolean;
  outstanding_today: number;
  outstanding_interest: number;
  fully_paid: boolean;
  total_paid: number;
  total_interest_paid: number;
  total_misc_paid: number;
  payments: SchoolLoanPaymentOut[];
  created_at: string;
  updated_at: string;
}

export interface SchoolLoanIn {
  lender_name: string;
  loan_amount: number;
  interest_rate: number;
  total_interest_due: number;
  collected_date: string;
  transaction_id?: number | null;
  notes?: string | null;
  is_active?: boolean;
}

// ── Payroll ───────────────────────────────────────────────────────────────────

export interface PayrollLine {
  staff_id: number;
  full_name: string;
  role: string | null;
  gross_salary: number;
  bonus: number;
  loan_deduction: number;
  advance_deduction: number;
  other_deductions: number;
  net_salary: number;
  is_paid: boolean;
  paid_date: string | null;
  entry_id: number | null;
  transaction_id?: number | null;
  /** Actual amount of the linked bank transaction (paid rows) */
  paid_amount?: number | null;
}

export interface PayrollLineIn {
  staff_id: number;
  gross_salary: number;
  bonus: number;
  other_deductions: number;
  notes?: string | null;
  transaction_id?: number;
}

export interface PayrollEntryOut {
  id: number;
  staff_id: number;
  full_name: string;
  period_year: number;
  period_month: number;
  gross_salary: number;
  bonus: number;
  loan_deduction: number;
  advance_deduction: number;
  other_deductions: number;
  net_salary: number;
  is_paid: boolean;
  paid_date: string | null;
  transaction_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  /** Actual amount of the linked bank transaction */
  paid_amount?: number | null;
  /** Amount added to bonus because the bank paid more than computed net */
}

// ── School Assets ─────────────────────────────────────────────────────────────

export interface Asset {
  id: number;
  name: string;
  category: string;
  purchase_date: string;
  purchase_cost: number;
  useful_life_years: number;
  depreciation_method: 'straight_line' | 'reducing_balance';
  residual_value: number;
  accumulated_depreciation: number;
  net_book_value: number;
  annual_depreciation: number | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AssetCreate {
  name: string;
  category: string;
  purchase_date: string;
  purchase_cost: number;
  useful_life_years: number;
  depreciation_method: 'straight_line' | 'reducing_balance';
  residual_value: number;
  notes?: string;
}

export interface AssetCategorySummary {
  category: string;
  cost: number;
  accumulated_depreciation: number;
  net_book_value: number;
  period_depreciation: number;
  count: number;
}

export interface AssetsSummary {
  start_date: string;
  end_date: string;
  asset_count: number;
  categories: AssetCategorySummary[];
  total_cost: number;
  total_accumulated_depreciation: number;
  total_net_book_value: number;
  total_period_depreciation: number;
}

// ── Tax (Nigeria CIT) ─────────────────────────────────────────────────────────

export interface TaxSummary {
  year: number | null;
  start_date: string | null;
  end_date: string | null;
  period_label: string;
  revenue_by_sector: Record<string, number>;
  other_income: Record<string, number>;
  admin_expenses: Record<string, number>;
  total_revenue: number;
  total_other_income: number;
  total_admin_expenses: number;
  gross_profit: number;
  profit_before_tax: number;
  add_backs: Record<string, number>;
  total_add_backs: number;
  adjusted_profit: number;
  company_size: string;
  tax_rate: number;
  tax_payable: number;
  minimum_tax: number;
  minimum_tax_applies: boolean;
  effective_tax_payable: number;
  /** Which law applies: "new" for periods ending on or after 1 January 2026. */
  rules: 'old' | 'new';
  development_levy: number;
  total_payable: number;
  fixed_assets: number;
  warnings: string[];
  transaction_count: number;
  flagged_categories: Array<{ category: string; amount: number; reason: string }>;
}

// ── Inventory ────────────────────────────────────────────────────────────────

export interface InventoryItem {
  id: number;
  name: string;
  sku: string | null;
  category: string;
  unit: string;
  unit_cost: number;
  unit_price: number;
  quantity_on_hand: number;
  reorder_level: number;
  is_low_stock: boolean;
  is_active: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface InventoryItemIn {
  name: string;
  sku?: string | null;
  category: string;
  unit?: string;
  unit_cost?: number;
  unit_price?: number;
  reorder_level?: number;
  is_active?: boolean;
  notes?: string | null;
}

export type StockRequestType = 'purchase' | 'sale';
export type StockRequestStatus = 'pending' | 'fulfilled' | 'cancelled';

export interface StockRequest {
  id: number;
  item_id: number;
  item_name: string;
  item_sku: string | null;
  request_type: StockRequestType;
  quantity: number;
  unit_amount: number;
  counterparty: string | null;
  status: StockRequestStatus;
  request_date: string;
  fulfilled_date: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface StockRequestIn {
  item_id: number;
  request_type: StockRequestType;
  quantity: number;
  unit_amount: number;
  counterparty?: string | null;
  request_date: string;
  notes?: string | null;
}

export type StockMovementType = 'purchase_in' | 'sale_out' | 'adjustment_in' | 'adjustment_out';

export interface StockMovement {
  id: number;
  item_id: number | null;
  item_name: string | null;
  movement_type: StockMovementType;
  quantity: number;
  unit_amount: number | null;
  unit_cost: number | null;
  date: string;
  request_id: number | null;
  transaction_id: number | null;
  notes: string | null;
  created_at: string;
}

export interface SalesSummary {
  total_sales_count: number;
  total_revenue: number;
  total_cost: number;
  total_profit: number;
  profit_margin_pct: number;
  sales_missing_cost_count: number;
}

export interface ItemReport {
  item_id: number;
  item_name: string;
  sku: string | null;
  category: string;
  quantity_on_hand: number;
  total_purchased_quantity: number;
  total_purchase_cost: number;
  total_sold_quantity: number;
  total_sale_revenue: number;
  costed_revenue: number;
  total_profit: number;
  profit_margin_pct: number;
  sales_missing_cost_count: number;
}

export interface StockAdjustmentIn {
  item_id: number;
  movement_type: 'adjustment_in' | 'adjustment_out';
  quantity: number;
  date: string;
  notes?: string | null;
}
// ── School Profile ────────────────────────────────────────────────────────────

export interface SchoolProfile {
  name: string;
  tagline?: string | null;
  phone?: string | null;
  website?: string | null;
  address?: string | null;
  country: string;
  /** Ready-to-render data URI (data:image/png;base64,...) or null */
  logo?: string | null;
  updated_at?: string | null;
}

export interface SchoolProfileIn {
  name: string;
  tagline?: string | null;
  phone?: string | null;
  website?: string | null;
  address?: string | null;
  country: string;
}

export interface AppSettings {
  transaction_splits_enabled: boolean;
  updated_at?: string | null;
}

// ── Teacher/Staff Bonuses ────────────────────────────────────────────────────

export interface BonusType {
  id: number;
  key: string;
  label: string;
  description: string | null;
  calculation_method: 'percentage' | 'flat_amount';
  basis_is_salary: boolean;
  default_percentage: number;
  is_active: boolean;
}

export interface BonusTypeIn {
  label: string;
  description?: string | null;
  calculation_method: 'percentage' | 'flat_amount';
  basis_is_salary: boolean;
  default_percentage: number;
  is_active?: boolean;
}

export type BonusFrequency = 'onetime' | 'monthly';

export interface TeacherBonus {
  id: number;
  staff_id: number;
  staff_name: string;
  bonus_type: string;
  percentage: number;
  basis_amount: number;
  amount: number;
  frequency: BonusFrequency;
  period_year: number;
  period_month: number;
  end_year: number | null;
  end_month: number | null;
  term_id: number | null;
  term_name: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface TeacherBonusIn {
  staff_id: number;
  bonus_type: string;
  percentage: number;
  basis_amount: number;
  frequency: BonusFrequency;
  period_year: number;
  period_month: number;
  end_year?: number | null;
  end_month?: number | null;
  term_id?: number | null;
  notes?: string | null;
}

// ── Payroll reconciliation ────────────────────────────────────────────────────

export type ReconcileStatus = 'matched' | 'underpaid' | 'overpaid' | 'not_paid';

export interface PayrollReconcileLine {
  row_number: number;
  name: string;
  account_number: string | null;
  expected_amount: number;
  paid_amount: number;
  difference: number;
  status: ReconcileStatus;
  transaction_ids: number[];
  paid_to: string | null;
  paid_date: string | null;
  note: string | null;
  /** other bank payments that look like this person's but were not used — a possible duplicate */
  extra_payment_ids: number[];
  extra_paid_amount: number;
  /** what the bank actually paid: the truth for account number and bank */
  paid_account: string | null;
  paid_bank: string | null;
  /** unpaid row + an unclaimed payment of about the same amount */
  suggested_payments: PayrollSuggestedPayment[];
  account_source: 'sheet' | 'directory' | null;
  directory_account: string | null;
  account_check: 'ok' | 'missing' | 'differs' | null;
  // Staff-directory cross-check; null when the row could not be linked to a staff member
  staff_id: number | null;
  staff_name: string | null;
  computed_net: number | null;
  net_difference: number | null;
  in_sync: boolean | null;
}

export interface PayrollSuggestedPayment {
  id: number;
  date: string;
  amount: number;
  vendor: string | null;
  account: string | null;
  bank: string | null;
}

export interface PayrollReconcileUnlinkedStaff {
  staff_id: number;
  full_name: string;
  computed_net: number;
}

export interface PayrollReconcileSkippedRow {
  row_number: number;
  reason: string;
  ignored: boolean;
  label: string;
}

export interface PayrollReconcileUnmatched {
  id: number;
  date: string;
  amount: number;
  description: string;
  vendor: string | null;
}

export interface PayrollReconcileSummary {
  rows: number;
  matched: number;
  underpaid: number;
  overpaid: number;
  not_paid: number;
  expected_total: number;
  paid_total: number;
  unmatched_payments: number;
  unmatched_total: number;
}

export interface PayrollReconcileResult {
  year: number;
  month: number;
  lines: PayrollReconcileLine[];
  skipped_rows: PayrollReconcileSkippedRow[];
  notes: string[];
  unlinked_staff: PayrollReconcileUnlinkedStaff[];
  unmatched_transactions: PayrollReconcileUnmatched[];
  summary: PayrollReconcileSummary;
  /** when this schedule was saved for the month */
  saved_at?: string | null;
}

export interface PayrollScheduleLineIn {
  row_number: number;
  name: string;
  amount: number;
  account_number: string | null;
}

export interface PayrollProcessIssue {
  staff_id: number;
  full_name: string;
  kind: string;
  message: string;
  expected: number | null;
  paid: number | null;
  computed: number | null;
}

export interface NextPayrollMonth {
  year: number;
  month: number;
}

// ── Chart of Accounts and accounting reports ─────────────────────────────────

export interface ChartAccount {
  code: string;
  name: string;
  description: string | null;
  category: 'Assets' | 'Liabilities' | 'Equity' | 'Income' | 'Expenses';
  statement_section: string;
  normal_balance: 'Debit' | 'Credit';
  scope: string | null;
  is_postable: boolean;
  status: string;
}

export interface ChartResponse {
  imported: boolean;
  accounts: ChartAccount[];
}

export interface ChartImportResult {
  created: number;
  updated: number;
  total: number;
}

export interface CategoryMappingRow {
  category: string;
  type: 'income' | 'expense';
  tx_count: number;
  total: number;
  account_code: string | null;
  suggested_code: string | null;
}

export interface MappingsResponse {
  chart_imported: boolean;
  rows: CategoryMappingRow[];
}

export interface UnmappedItem {
  category: string;
  type: 'income' | 'expense';
  count: number;
  amount: number;
}

export interface PLAccountLine {
  code: string;
  name: string;
  amount: number;
}

export interface PLSection {
  section: string;
  total: number;
  accounts: PLAccountLine[];
}

export interface ProfitAndLoss {
  start_date: string;
  end_date: string;
  sections: PLSection[];
  gross_profit: number;
  operating_profit: number;
  profit_before_tax: number;
  net_profit: number;
  unmapped_income: number;
  unmapped_expense: number;
  unmapped: UnmappedItem[];
}

export interface TrialBalanceRow {
  code: string;
  name: string;
  category: string;
  debit: number;
  credit: number;
}

export interface TrialBalance {
  start_date: string;
  end_date: string;
  rows: TrialBalanceRow[];
  total_debit: number;
  total_credit: number;
  balanced: boolean;
  unmapped: UnmappedItem[];
}

export interface LedgerRow {
  id: number;
  date: string;
  type: 'income' | 'expense';
  category: string;
  debit: number;
  credit: number;
  description: string | null;
  vendor: string | null;
}

export interface Ledger {
  code: string;
  name: string;
  category: string;
  rows: LedgerRow[];
  total_debit: number;
  total_credit: number;
  start_date: string;
  end_date: string;
}

// ── Financial Reports hub ────────────────────────────────────────────────────
export type ReportColumnKind = 'text' | 'money' | 'date' | 'pct';
export interface FinancialReport {
  slug: string;
  title: string;
  subtitle: string;
  estimate: boolean;
  current_only: boolean;   // shows today's balances whatever date is picked
  assumptions: string[];
  start_date: string;
  as_at: string;
  summary: { label: string; value: number | string; kind: ReportColumnKind }[];
  sections: {
    title: string;
    note: string | null;
    columns: { key: string; label: string; kind: ReportColumnKind }[];
    rows: Record<string, string | number | boolean>[];
    total: Record<string, string | number> | null;
  }[];
}

export type SystemLogLevel = 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';

export interface SystemLogEntry {
  id: number;
  level: SystemLogLevel;
  source: string;
  message: string;
  detail: string | null;
  timestamp: string;
}

export interface LibraryBookInput {
  title: string;
  subject: string | null;
  class_level: string | null;
  copies: number;
}

export interface LibraryBook extends LibraryBookInput {
  id: number;
  on_loan: number;
  available: number;
}

export interface BookLoan {
  id: number;
  book_id: number;
  book_title: string;
  teacher_name: string;
  quantity: number;
  issued_on: string;
  returned_on: string | null;
}

export interface LibraryTeacher {
  id: number;
  full_name: string;
}
