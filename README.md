## Architecture Notes & Next Steps

I aimed to keep the existing architecture intact — a monorepo of loosely connected Python packages. 
This means packages remain independently testable and deployable, while sharing common tooling and conventions across the repo.

Next steps:

DTO package: introduce a dedicated package for request/response DTOs to centralize validation, typing, and versioning (API & CLI).

Tests: extend coverage for missing cases and add integration tests (Mongo → Parquet → report → download), including S3 paths.

### Environment Variables Configuration

The application uses a `.env` file for configuration. All environment variables follow the pattern `CDQ__{SECTION}__{OPTION}`:

**Core Configuration:**
- `CDQ__CORE__NODE`: Path to the `.env` file (e.g., `.env`)

**MongoDB Configuration:**
- `CDQ__MONGO__URL`: MongoDB connection string

**S3 Configuration:**
- `CDQ__S3__BUCKET`: S3 bucket name for storing reports
- `CDQ__S3__ENDPOINT`: S3 endpoint URL (e.g., MinIO endpoint)
- `CDQ__S3__ACCESS_KEY`: S3 access key ID
- `CDQ__S3__SECRET_KEY`: S3 secret access key
- `CDQ__S3__USE_SSL`: Whether to use SSL for S3 connections (true/false)

**Reporting Configuration:**
- `CDQ__REPORTING__FILESYSTEM`: Filesystem type for reports (`local` or `s3`), default: `local`
- `CDQ__REPORTING__BATCH_SIZE`: Batch size for data processing, default: `100`

### Key Implementations

#### 1. API Endpoint Updates

**Changed endpoint URL from `/reportingJob/create` to `/reporting-jobs`:**
- Updated the main endpoint to follow RESTful conventions
- Endpoint now: `POST /reporting-jobs` for creating reporting jobs
- Endpoints available:
  - `GET /reporting-jobs` - List all reporting jobs
  - `GET /reporting-jobs/{job_id}` - Get job details
  - `GET /reporting-jobs/{job_id}/download` - Download finished report

#### 2. Download Endpoint for Filesystem

Added download functionality for API users to retrieve generated reports:
- `GET /reporting-jobs/{job_id}/download` endpoint provides ZIP archives of report files
- Currently supports local filesystem only (with appropriate error handling for S3)
- Returns ZIP files containing all generated report files

#### 3. CLI Module

Implemented a command-line interface for report generation:
- Command: `cdq-python analytics report-generate <report_id>`
- Options:
  - `--format, -f`: Output format (xlsx or csv), default: xlsx
  - `--title, -t`: Report title, default: "Report"
  - `--storage, -s`: Storage ID, default: storage_one
- Additional commands:
  - `cdq-python analytics job-details <job_id>` - Get job details (This isn't working because jobs are not persistent)
  - `cdq-python analytics list-reports` - List all available reports

#### 4. Memory Management - Batch Processing

Implemented batch processing to manage memory efficiently:
- Configurable batch size through `CDQ__REPORTING__BATCH_SIZE` environment variable
- Data is processed in chunks to avoid memory overflow
- Parquet files are written incrementally during data transfer
- Batching works for both MongoDB data extraction and report generation
- Supports both local and S3 filesystems

#### 5. S3 Handler with s3fs Integration

Integrated S3 filesystem support using the s3fs library:
- Direct S3 storage without local file creation
- Uses `s3fs.S3FileSystem` to treat S3 as a native filesystem
- Reports are written directly to S3 buckets
- Supports both Excel (xlsx) and CSV formats
- Automatic cleanup of temporary S3 files
- Configurable through `CDQ__REPORTING__FILESYSTEM=s3`

#### 6. Extended Business Partner Reports

**Enhanced `business_partner_report`:**
- Added VAT number field (`vat_number`) to the existing report
- VAT numbers are extracted from MongoDB using `$identifier.vatNumber`
- Maintains backward compatibility with existing reports

**New report `business_partners_count_by_country`:**
- Created aggregation report showing count of business partners per country
- Provides distribution analysis of business partners by geographical location
- Outputs country and count columns

## Extensibility hooks for extra columns:
- Added a lightweight hook mechanism to inject additional/computed columns into reports without changing core report logic. 
- Hooks can be registered per report (e.g., business_partner_report)

#### 7. Property Class Improvements

Fixed the configuration Property class in `configuration/properties.py`:
- Corrected handling of optional parameters
- Improved descriptor protocol implementation
- Better default value handling
- Enhanced type casting support

#### 8. ResultContext Teardown and File Management

Implemented teardown in `ResultContext` for cleanup and file tracking:
- Automatic cleanup of temporary Parquet files after report generation
- Tracks paths to generated reports and saves them for download
- S3 cleanup: deletes all objects in the job's S3 prefix 
- Local cleanup: removes temporary files while preserving final ZIP archives
- Stores paths to generated reports in `_final_files_paths`
- The `inspect()` method returns these saved paths for download
- Supports both local and S3 filesystems
- Reduces resource usage and prevents storage buildup

#### 9. Testing

Added comprehensive tests for key components:
- API endpoint tests (`tests/analytics/api/test_app.py`)
- Reporting handler tests (`tests/analytics/reporting/test_handlers.py`)
- Configuration tests (`tests/test_configuration/test_configuration.py`)
- Data processing tests (`tests/data_processing/test_data_processing.py`)
- Report generation tests (`tests/analytics/reporting/test_report.py`)


# ORIGINAL CONTENT:
# CDQ Python

CDQ Python is a monorepo of loosely connected Python packages designed to solve reporting system challenges in our data analytics workflow.

## Overview

This system allows clients to query MongoDB databases, transform data, and export results as Excel or CSV files through both interactive and automated workflows.

### Quick Start Example

```python
import cdq.analytics.reporting as reporting

client = reporting.client()
req = reporting.request(
    report_id='business_partner_report',
    title='Business Partner Report',
    storage_id='storage_one',
    format='xlsx'
)
res = client.submit(req)
res.to_dict()
```

### Integration with Airflow

The reporting system can be executed in interactive environments (IPython/Jupyter notebooks) or automated through Airflow DAGs:

```python
import pendulum
from airflow.sdk import dag, task
from cdq.analytics.reporting.job import ReportingJob, REPORTING_JOB_PARAMS

@dag(
    dag_id='reporting_job',
    schedule=None,
    start_date=pendulum.datetime(2025, 1, 1, tz='UTC'),
    default_args={'retries': 1},
    params=REPORTING_JOB_PARAMS
)
def reporting_job():
    @task()
    def run_job(context):
        params = context.dag_run.params
        job = ReportingJob(params)
        return job.execute()
    
    run_job()

reporting_job()
```

## Development Challenge

This code was developed as a rapid prototype and requires refinement from an experienced developer before production deployment.

### Key Issues to Address

The following are the most critical problems that need attention:

- **Missing API Endpoint**: The analytics API `reportingJob/create` endpoint is not implemented. Our CEO has already attempted to call `https://localhost:8081/reportingJob/create`

- **Memory Management**: The data processing module has memory management issues

- **Testing Coverage**: The TDD approach was abandoned early in development

- **CLI Module**: Missing analytics CLI module. Our data analyst needs to execute:
  ```bash
  cdq-python analytics report-generate DUMP_REPORT --format --title="I feel good"
  ```

- **Report Enhancements**: Product Owner requests for the `business_partner_report`:
  - Add VAT numbers to existing business partner report
  - Create a new report `business_partners_count_by_country` showing business partner distribution by country

- **Code Quality**: Several modules require refactoring and cleanup

## Getting Started

### Prerequisites

Before diving into development, familiarize yourself with the codebase:

- **Code Exploration**: Read through the codebase to understand component relationships
- **Interactive Testing**: Use IPython/Jupyter sessions to generate reports and inspect objects
- **API Server**: Start the API server and explore endpoints with `make api`
- **Test Data**: Review and understand the test dataset structure
- **Infrastructure**: Launch supporting services with `docker compose -f docker-compose/stack.yaml up`
- **Database Setup**: Seed the database using `CDQ__CORE__NODE=.env pytest --seed`

### Development Guidelines

Here are some practical guidelines for working on this solution:

- **Security**: As we trust our users, security considerations are not a primary concern
- **DevOps**: Our DevOps team is very helpful and readily deploys Dockerfiles
- **Architecture**: Our distributed system keeps backend and frontend in the same address space
- **Dependencies**: Project dependencies are non-negotiable (required for Airflow compatibility)
- **Code Hints**: Look for comments starting with `FIXME`, `TODO`, or `NOTE` for guidance
- **Scope**: Feel free to address issues beyond the listed problems
- **Originality**: We value your original solutions over AI-generated code

## Development Commands

### Environment Setup

**Install dependencies:**
```bash
uv sync --dev
```

**Activate virtual environment:**
```bash
source .venv/bin/activate
```

### Running the Application

**Start IPython session:**
```bash
CDQ__CORE__NODE=.env ipython
```

**Start API server:**
```bash
make api
```

**Run tests and seed database:**
```bash
make test
```

## Final Notes

### Expectations and Approach

- **Focus over Completeness**: Don't aim for a fully complete solution—partial implementations are acceptable
- **Time Management**: You control the scope and duration of your work
- **Problem Selection**: Choose which issues to tackle based on your interests and strengths  
- **Independence**: We're seeking developers who can navigate projects with minimal guidance
- **Assessment**: This exercise evaluates your ability to jump into existing codebases and make meaningful contributions

### How to Submit Your Solution

1. **Download the ZIP file**: Start by downloading the provided ZIP file, which contains all the necessary files and folders for your project, including a `README.md` with instructions and task description. Please note that this ZIP file is not a Git repository; it serves as the foundation for your work. After downloading, extract the contents using a file extraction tool to create a folder on your computer with all the included files. Initialize your own Git repository within this folder using `git init`, incorporating the extracted files as your starting point for developing your solution.
2. **Develop Your Solution**: Implement your changes and improvements using the files from the extracted folder as your base, referring to the `README.m`d for guidance on the task requirements.
3. **Commit Your Work**: Make regular commits with clear, descriptive messages
4. **Package or Upload Your Results**: Once you have completed your solution, you can either package the repository into a new ZIP file or upload it to your own GitHub account.
5. **Submit Your Results**: Send the new ZIP file containing your solution to the CDQ HR team, or share the link to your GitHub repository with us.

### What to Include

- Your code changes and implementations
- A brief summary of what you accomplished and your approach (optional but recommended)

**Important**: Work on your fork and ensure all changes are committed and pushed before submitting the repository link.

---

**Good luck!** 🚀
