## clear Environments and constole:
rm(list = ls(all.names = TRUE))


##  Process_AERMOD_test_cases_output.R
##  June 03, 2021
##

##
##  Read AERMOD POST (.PST) files for all test cases and create rdata files for each case.
##  Resulting .rdata files can be used as inputs for the "compare_AERMOD_test_Cases.R script
##  for statistical analysis and model comparison. 
##
##  Note: Processing will result in deletion of postfiles.
##

## clear global environments:
rm(list=ls())

##
##  Load R packages
##
library(ggplot2)
require(gridExtra)
require(reshape2)
##
#####################################################
##
##  Define case work directory, postfiles (input) directory, and rdata_dir (output) directory.

##  Define test case 1 identifier
testcase_names <- c("aermet24142_aermod24142","aermet24142_aermod26135","aermet26135_aermod26135")

##  Set working directory

working_dir <- normalizePath(getwd(),winslash="\\",mustWork=NA)
setwd(working_dir)

for (j in 1:length(testcase_names)){
  
  testcase_name <- testcase_names[j]
  print(paste("Now examining", testcase_name))
  
  ##
  ###################################################
  ##
  
  
  ##  Define postfiles directory for test case.
  post_dir <- paste(working_dir, "\\", testcase_name, "\\postfiles\\",sep="")
  
  ##  Define rdata directory for test case.  Create directory if does not exist.
  rdata_dir <- paste(working_dir, "\\", testcase_name, "\\rdata\\",sep="")
  if(!dir.exists(rdata_dir)) {
    dir.create(rdata_dir,showWarnings = FALSE)
  }
  
  ######################################################
  ##  END USER INPUT SECTION
  ########################################################################################################################
  ##
  source(paste(working_dir, "\\read_POS_TESTDEP.fun.R", sep=""))
  source(paste(working_dir, "\\read_POS.fun.R", sep=""))
  
  #
  #  Define AERMOD test cases
  #
  # get full path and filenames to the *.sfc files
  cases<-list.files(path=post_dir,full.names=T,pattern="\\.PST$",recursive=T,include.dirs=T)
  case_names <- list.files(path=post_dir,full.names=F,pattern="\\.PST$",recursive=T,include.dirs=F)
  case_names <- gsub(".PST$","",basename(case_names))
#  cases <- c("ALLSRCS_AREA_01H","ALLSRCS_AREAP_01H","ALLSRCS_BLINE_01H","ALLSRCS_CIRC_01H",
#             "ALLSRCS_LINE_01H","ALLSRCS_OPENPIT_01H","ALLSRCS_RLINEB_01H","ALLSRCS_RLINEB2_01H",
#             "ALLSRCS_RLINEBA_01H","ALLSRCS_RLINEDE_01H","ALLSRCS_STACK_01H","ALLSRCS_STACKDW_01H",
#             "ALLSRCS_VOL_01H","PSET2A.PST","SURFCOAL_01H", "SURFCOAL_ACTVTY_01H","SURFCOAL_NPIT_01H",
#             "SURFCOAL_OTHERS_01H","SURFCOAL_ROADS_01H","SURFCOAL_SPIT_01H")
  #
  #  Loop through AERMOD test cases to create rdata files
  #
  for (i in 1:length(cases)){
    
    print(cases[i])
    
    case_postdata <- cases[i] #paste(post_dir,cases[i],".PST",sep="")
    
    if(!file.exists(case_postdata)) {
      print(paste(case_postdata, "does not exist."))
    } else if( file.exists(case_postdata) ) {
      if( case_names[i]=="TESTGAS_01H" || case_names[i]=="TESTGAS2_01H" || case_names[i]=="TESTPART_01H" || 
          case_names[i]=="TESTPRT2_01H"|| case_names[i]=="TESTPRT2_MON") {
        postdata <- read_POS_TESTDEP.fun(case_postdata)
      } else {
        postdata <- read_POS.fun(case_postdata)
      }
    }
    
    
    ####################
    #  Save rdata files to rdata_dir and print message  
    if (length(postdata) > 1) {
      print("here we go again")
      save(postdata,file=file.path(rdata_dir,paste(case_names[i],".rdata",sep="")))
      print(paste("completed creation of ",cases[i],".rdata file",sep=""))
    }
    #Remove case data 
    rm(postdata)
    
    #delete FORTRAN .PST files from postfiles directory
    #  file.remove(paste(post_dir,cases[i],".PST",sep=""))
    
  }
  
  print("processing rdata files complete")
}
##
########################################################################################################################

