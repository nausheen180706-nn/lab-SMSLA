## clear Environments and constole:
rm(list = ls(all.names = TRUE))


##  Compare_AERMOD_test_cases.R
##  June 03, 2021
##

##
##  Read .rdata files created with the "Process_AERMOD_test_cases_output.R" script for all test cases from 
##  two sets of AERMET/AERMOD model configurations and loop through cases to create model comparison plots 
##  and statistics for each case.

## clear global environments:
rm(list=ls())

##
##  Load R packages
library(ggplot2)
require(gridExtra)
require(reshape2)
##
#####################################################
##
##  Define case work directory, postfiles (input) directory, and rdata_dir (output) directory.

##  Define test case 1 identifier
testcase_names1 <- c("aermet24142_aermod24142","aermet24142_aermod24142","aermet24142_aermod26135")
testcase_names2 <- c("aermet24142_aermod26135","aermet26135_aermod26135","aermet26135_aermod26135")


##
###################################################
##
##  Set working directory
working_dir <- normalizePath(getwd(),winslash="\\",mustWork=NA)
setwd(working_dir)

for (j in 1:length(testcase_names1)){
  
  testcase1 <- testcase_names1[j]
  testcase2 <- testcase_names2[j]
  
  print(paste("Now examining", testcase1, "and", testcase2))
  
  
  ##  Define rdata directory for test case.  
  rdata_dir1 <- paste(working_dir,"\\",testcase1, "\\rdata\\",sep="")
  rdata_dir2 <- paste(working_dir,"\\",testcase2, "\\rdata\\",sep="")
  
  ## Define output directory.  Create directory if it does not exist.
  plots_dir <- paste(working_dir,"\\plots_", testcase1, "_v_", testcase2,"\\", sep="")
  if(!dir.exists(plots_dir)) {
    dir.create(plots_dir,showWarnings = FALSE)
  }
  ######################################################
  ##  END USER INPUT SECTION
  ########################################################################################################################
  #
  #  Define AERMOD test cases
  #
  case1_files<-list.files(path=rdata_dir1,full.names=T,pattern="\\.rdata$",recursive=T,include.dirs=T)
  case1_names <- list.files(path=rdata_dir1,full.names=F,pattern="\\.rdata$",recursive=T,include.dirs=F)
  case1_names <- gsub(".rdata$","",basename(case1_names))

  case2_files<-list.files(path=rdata_dir2,full.names=T,pattern="\\.rdata$",recursive=T,include.dirs=T)
  case2_names <- list.files(path=rdata_dir2,full.names=F,pattern="\\.rdata$",recursive=T,include.dirs=F)
  case2_names <- gsub(".rdata$","",basename(case2_names))

  # check that case names are congruent
#  for (n in 1:length(case1_names)) {
#	  if(!case1_names[n]==case2_names[n]) {
#	    print(paste("check the case names are the same in the ",testcase1, " and ",testcase2, " rdata directories"))
#	    break
#	  }
#  }

  cases = case1_names  
  count = 0 
  missing_count = 0
  
  for (i in 1:length(cases)) {
    print(cases[i])
    
    case1_postdata <- case1_files[i] #paste(rdata_dir1, cases[i], ".rdata", sep = "")
    if (!file.exists(case1_postdata)) {
      print(paste(case1_postdata, "does not exist."))
      case1 <- FALSE
    } else {
      load(case1_postdata)
      case1_postdata <- postdata # note the processing scripts named all .rdata files "postdata"
      #case1_postdata <- case_postdata[!duplicated(case_postdata),]
      case1 <-TRUE
    }
    
    case2_postdata <- case2_files[i] #paste(rdata_dir2, cases[i], ".rdata", sep = "")
    if (!file.exists(case2_postdata)) {
      print(paste(case2_postdata, "does not exist."))
      case2 <- FALSE
    } else {
      load(case2_postdata)
      case2 <- TRUE
      case2_postdata <- postdata
      #case2_postdata <- case_postdata[!duplicated(case_postdata),]
    }
    
    # if (nrow(case1_postdata) != nrow(case2_postdata)){
    #   print("Cannot compare case, postfiles different lengths")
    #   case1 <- FALSE
    # }

    if (case1 & case2) {
      count = count + 1
      print(count)
      #  Combine data for each test case by DATE and RECEPTOR
      
      comb_data <- merge(case1_postdata, case2_postdata[!duplicated(case2_postdata[, c("date", "Xcoord", "Ycoord")]), ],
                          by = c("date", "Xcoord", "Ycoord"), suffixes = c(".1", ".2"), all.x = T)
      
      ptitle <- paste(cases[i], "All ", sep = " - ")
      comp_avgconc <- ggplot(data = comb_data, aes(x = avgconc.1, y = avgconc.2)) +
        geom_point() + theme_bw() +
        xlab(testcase1) + ylab(testcase2) + ggtitle(ptitle) +
        geom_abline(slope=1, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_abline(slope=2, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_abline(slope=0.5, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_smooth(method = "lm", se = TRUE, color = "blue",linetype="dashed",size=1.5) +
        ylim(c(0, NA)) + xlim(c(0, NA))
      
      
      case1_postdata_max <- aggregate(case1_postdata$avgconc, 
                                      by = list(case1_postdata$Xcoord,case1_postdata$Ycoord), 
                                      max)
      names(case1_postdata_max) <- c("Xcoord","Ycoord","avgconc")
      
      case2_postdata_max <- aggregate(case2_postdata$avgconc, 
                                      by = list(case2_postdata$Xcoord,case2_postdata$Ycoord), 
                                      max)
      names(case2_postdata_max) <- c("Xcoord","Ycoord","avgconc")
      
      comb_data_max <- merge(case1_postdata_max, case2_postdata_max, by = c("Xcoord", "Ycoord"), suffixes = c(".1", ".2"), all = T)
      
      ptitle <- paste(cases[i], "Max ", sep = " - ")    
      comp_avgconc_max <-  ggplot(data = comb_data_max, aes(x = avgconc.1, y = avgconc.2)) +
        geom_point() + theme_bw() +
        xlab(testcase1) + ylab(testcase2) + ggtitle(ptitle) +
        geom_abline(slope=1, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_abline(slope=2, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_abline(slope=0.5, intercept = 0,size=1.3, na.rm = FALSE, show.legend = NA)+ 
        geom_smooth(method = "lm", se = TRUE, color = "blue",linetype="dashed",size=1.5) +
        ylim(c(0, NA)) + xlim(c(0, NA))
      
      
      # XY plots, max
      ptitle <- paste(cases[i], testcase1, sep = " - ")    
      case1_xy_max <- ggplot(case1_postdata_max, aes(x=Xcoord,y=Ycoord,color=avgconc)) + 
        geom_point() + scale_color_gradientn(colours = c("blue","orange","red")) +
        ggtitle(ptitle) + theme_bw()+ 
        theme(axis.title=element_text(size=10), plot.title=element_text(size=10))
      
      ptitle <- paste(cases[i], testcase2, sep = " - ")    
      case2_xy_max <- ggplot(case2_postdata_max, aes(x=Xcoord,y=Ycoord,color=avgconc)) + 
        geom_point() + scale_color_gradientn(colours = c("blue","orange","red")) +
        ggtitle(ptitle) + theme_bw()+ 
        theme(axis.title=element_text(size=10), plot.title=element_text(size=10))
      
      
      
      comb_data$abs_delt <- comb_data$avgconc.1 - comb_data$avgconc.2
      
      delta_postdata_max <- aggregate(comb_data$abs_delt, 
                                      by = list(case1_postdata$Xcoord,case1_postdata$Ycoord), 
                                      max)
      names(delta_postdata_max) <- c("Xcoord","Ycoord","abs_delt")
      
      #xy plots, delta and ratio    
      ptitle <- paste0(cases[i], " Max Delt (",testcase1," - ",testcase2,")")    
      delta_xy_max <- ggplot(delta_postdata_max, aes(x=Xcoord,y=Ycoord,color=abs_delt)) + 
        geom_point() + scale_color_gradientn(colours = c("blue","orange","red")) +
        ggtitle(ptitle) + theme_bw()+ 
        theme(axis.title=element_text(size=10), plot.title=element_text(size=10))
      
      
      comb_data$ratio <- comb_data$avgconc.1 / comb_data$avgconc.2   
      comb_data$ratio[is.nan(comb_data$ratio)] <- 0
      comb_data$ratio[is.infinite(comb_data$ratio)] <- 0
      ratio_postdata_max <- aggregate(comb_data$ratio, 
                                      by = list(case1_postdata$Xcoord,case1_postdata$Ycoord), 
                                      max)
      names(ratio_postdata_max) <- c("Xcoord","Ycoord","ratio")
      
      ptitle <- paste0(cases[i], " Max Ratio (",testcase1, " / ",testcase2,")")    
      ratio_xy_max <- ggplot(ratio_postdata_max, aes(x=Xcoord,y=Ycoord,color=ratio)) + 
        geom_point() + scale_color_gradientn(colours = c("blue","orange","red")) +
        ggtitle(ptitle) + theme_bw() + 
        theme(axis.title=element_text(size=10),plot.title=element_text(size=10))
      
      
      fname <- paste(plots_dir, "/", cases[i], ".png", sep = "")
      png(filename = fname, height = 8, width = 10, units = "in", res = 200)
      grid.arrange(comp_avgconc, comp_avgconc_max,
                   case1_xy_max, case2_xy_max, 
                   delta_xy_max, ratio_xy_max, nrow = 3)
      dev.off()
      
      
      ###################################################################################################
      ##  Calculate statistics
      ##
      print("Calculating statistics.")
      # Calculate number of data points in run
      nobs <- nrow(case1_postdata)
      # Calculate number of hours in run
      hour <- case1_postdata[, "date"]
      hours <- split(case1_postdata, case1_postdata$date)
      nhours <- length(hours)
      # Calculate number of receptors in run
      allreceps <- as.data.frame(case1_postdata[, 1:2])
      receps <- unique(allreceps)
      nreceps <- length(receps[, 1])
      
      print("Calculating mean concentrations")
      # Calculate mean concentrations
      conc1mean <- (mean(case1_postdata[, "avgconc"], trim = 0, na.rm = TRUE))
      conc2mean <- (mean(case2_postdata[, "avgconc"], trim = 0, na.rm = TRUE))
      # Calculate the average ratio between concentrations
      conc1 <- as.data.frame(case1_postdata[, "avgconc"], na.rm = TRUE)
      conc2 <- as.data.frame(case2_postdata[, "avgconc"], na.rm = TRUE)
      allconcs <- cbind(conc1, conc2)
      conccolnames <- c("conc1", "conc2")
      concratio <- with(allconcs, conc1 / conc2)
      avgconcratio <- mean(concratio[, 1], trim = 0, na.rm = TRUE)
      # Calculate the average difference between concentrations (mean bias)
      concdiff <- with(allconcs, conc1 - conc2)
      meanbias <- mean(concdiff[, 1], trim = 0, na.rm = TRUE)
      # Calculate the average absolute difference between concentrations (mean error)
      concabsdiff <- with(allconcs, abs(conc1 - conc2))
      meanerror <- mean(concabsdiff[, 1], trim = 0, na.rm = TRUE)
      # Calculate the average relative difference between concentrations
      concreldiff <- with(allconcs, ((conc1 - conc2) / conc1), na.rm = TRUE)
      avgreldiff <- mean(concreldiff[, 1], trim = 0, na.rm = TRUE)
      # Calculate the normalized mean bias
      concdiffsum <- sum(concdiff[, 1], trim = 0, na.rm = TRUE)
      conc2sum <- sum(conc2[, 1], trim = 0, na.rm = TRUE)
      normmeanbias <- (concdiffsum / conc2sum)
      # Calculate the normalized mean error
      concabsdiffsum <- sum(concabsdiff[, 1], trim = 0, na.rm = TRUE)
      normmeanerror <- (concabsdiffsum / conc2sum)
      # Calculate the fractional bias
      concavg <- ((conc1 + conc2) / 2)
      concavgsum <- sum(concavg[, 1], trim = 0, na.rm = TRUE)
      fracbias <- mean(concdiffsum / concavgsum)
      # Calculate the fractional error
      fracerror <- mean(concabsdiffsum / concavgsum)
      # Calculate the correlation coefficient
      corrcoeff <- cor(conc1, conc2)
      # Calculate the robust highest concentration (RHC) based on top 26 values
      # where:  RHC = X(R) + Theta * log((3R-1)/2)
      conc1desc <- conc1[order(conc1[, 1], decreasing = TRUE), ]
      conc2desc <- conc2[order(conc1[, 1], decreasing = TRUE), ]
      conc1top26 <- as.data.frame(conc1desc[1:26])
      conc2top26 <- as.data.frame(conc2desc[1:26])
      XBAR1 <- mean(conc1top26[1:25, ])
      XBAR2 <- mean(conc2top26[1:25, ])
      X1 <- conc1top26[26, ]
      X2 <- conc2top26[26, ]
      THETA1 <- (XBAR1 - X1)
      THETA2 <- (XBAR2 - X2)
      R <- (26)
      RHC1 <- (X1 + THETA1 * log10((3 * R - 1) / 2))
      RHC2 <- (X2 + THETA2 * log10((3 * R - 1) / 2))
      # Calculate the fractional bias based on top 26 values
      concdifftop26 <- with(allconcs, conc1top26 - conc2top26)
      concdiffsumtop26 <- sum(concdifftop26[, 1], trim = 0, na.rm = TRUE)
      concavgtop26 <- ((conc1top26 + conc2top26) / 2)
      concavgsumtop26 <- sum(concavg[, 1], trim = 0, na.rm = TRUE)
      fracbiastop26 <- mean(concdiffsumtop26 / concavgsumtop26)
      print("Completed Calculating statistics.")
      
      
      casename <- c(cases[i])
      
      stats <- c(
        casename, nhours, nreceps, nobs, conc1mean, conc2mean, avgconcratio, meanbias, meanerror,
        avgreldiff, normmeanbias, normmeanerror, fracbias, fracerror, corrcoeff, RHC1, RHC2, fracbiastop26
      )
      if (!exists("all_stats")) {
        all_stats <- stats
      } else {
        all_stats <- rbind(all_stats, stats)
      }
      
      
      ###################################################################################################
      ##  Write to .csv
      ##
      # Remove case data
      #rm(case1_postdata, case2_postdata, comp_avgconc, fname)
      print("Removed case data.")
    }
    else{
      missing_count = missing_count + 1
    }
  }
  
  print("Combining statistics for file saving.")
  all_stats_df <- as.data.frame(all_stats,row.names=FALSE)
  colnames_df <- c("Case Name","nhours","nreceps","nobs","conc1mean","conc2mean","avgconcratio","meanbias","meanerror",
                   "avgreldiff","normmeanbias","normmeanerror","fracbias","fracerror","corrcoeff","RHC1","RHC2",
                   "fracbias-top26")
  
  write.table(all_stats_df,file=paste(plots_dir,"/comparison_stats.csv",sep=""), sep=",",col.names=colnames_df,row.names=FALSE)
  print("Compare_AERMOD_test_cases.R processing complete")
  
  if (!count == length(cases)){
    print(paste(missing_count, " cases were not compared."))
  }
  ##
  ########################################################################################################################
  
}
